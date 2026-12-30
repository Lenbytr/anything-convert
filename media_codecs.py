"""
Anything Convert — códecs de video, audio, documentos y archivos comprimidos.
Video y audio usan FFmpeg (incluido vía imageio-ffmpeg), documentos usan PyMuPDF
y los comprimidos usan zipfile / tarfile / py7zr. Todo se ejecuta en local.
"""

from __future__ import annotations

import base64
import dataclasses
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_VIDEO_SEM = threading.Semaphore(1)  # un video a la vez para no saturar la CPU
_AUDIO_SEM = threading.Semaphore(3)
_ARCHIVE_SEM = threading.Semaphore(2)
_PROCS_LOCK = threading.Lock()
_ACTIVE_PROCS: set[subprocess.Popen] = set()
_HW_H264_CACHE: Optional[str] = None
_HW_CHECKED = False

ProgressCb = Optional[Callable[[float], None]]


def terminate_active_processes() -> int:
    """Termina limpiamente todos los subprocesos FFmpeg en curso (cancelar / cerrar app)."""
    killed = 0
    with _PROCS_LOCK:
        procs = list(_ACTIVE_PROCS)
    for proc in procs:
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                killed += 1
        except Exception:
            pass
    return killed

# --------------------------------------------------------------------------
# Catálogos (código -> (extensión, descripción))
# --------------------------------------------------------------------------
VIDEO_FORMATS: Dict[str, Tuple[str, str]] = {
    "MP4": (".mp4", "H.264 + AAC universal"),
    "MKV": (".mkv", "Matroska H.264"),
    "MOV": (".mov", "QuickTime H.264"),
    "WEBM": (".webm", "VP9 + Opus para web"),
    "AVI": (".avi", "AVI clásico MPEG-4"),
    "WMV": (".wmv", "Windows Media Video"),
    "FLV": (".flv", "Flash Video"),
    "M4V": (".m4v", "MPEG-4 estilo Apple"),
    "MPG": (".mpg", "MPEG-2 clásico"),
    "3GP": (".3gp", "Móvil 3GPP"),
    "TS": (".ts", "MPEG Transport Stream"),
}

AUDIO_FORMATS: Dict[str, Tuple[str, str]] = {
    "MP3": (".mp3", "MPEG Layer 3 universal"),
    "WAV": (".wav", "PCM sin pérdida"),
    "FLAC": (".flac", "Sin pérdida comprimido"),
    "AAC": (".aac", "Advanced Audio Coding"),
    "M4A": (".m4a", "AAC en contenedor Apple"),
    "OGG": (".ogg", "Vorbis libre"),
    "OPUS": (".opus", "Opus voz y música"),
    "WMA": (".wma", "Windows Media Audio"),
    "AIFF": (".aiff", "Apple sin pérdida"),
    "AC3": (".ac3", "Dolby Digital"),
}

DOCUMENT_FORMATS: Dict[str, Tuple[str, str]] = {
    "PDF": (".pdf", "Documento portátil"),
    "TXT": (".txt", "Texto plano"),
    "HTML": (".html", "Página web"),
    "MD": (".md", "Markdown"),
    "CBZ": (".cbz", "Cómic con páginas en ZIP"),
}

ARCHIVE_FORMATS: Dict[str, Tuple[str, str]] = {
    "ZIP": (".zip", "Comprimido universal"),
    "7Z": (".7z", "Máxima compresión LZMA2"),
    "TAR": (".tar", "Contenedor sin compresión"),
    "TAR.GZ": (".tar.gz", "TAR con Gzip"),
    "TAR.BZ2": (".tar.bz2", "TAR con Bzip2"),
    "TAR.XZ": (".tar.xz", "TAR con XZ"),
}

ARCHIVE_INPUT_SUFFIXES = (
    ".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".tbz", ".txz",
    ".zip", ".7z", ".tar",
)


# --------------------------------------------------------------------------
# FFmpeg
# --------------------------------------------------------------------------
_FFMPEG: Optional[str] = None


def ffmpeg_exe() -> str:
    global _FFMPEG
    if _FFMPEG is None:
        found = shutil.which("ffmpeg")
        if found:
            _FFMPEG = found
        else:
            import imageio_ffmpeg

            _FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
    return _FFMPEG


def _crf(q: int) -> int:
    q = max(10, min(100, int(q)))
    return int(round(35 - (q / 100.0) * 17))


def _qscale(q: int) -> int:
    q = max(10, min(100, int(q)))
    return max(2, min(28, int(round(2 + (100 - q) / 100.0 * 18))))


def _kbps(q: int) -> int:
    q = max(10, min(100, int(q)))
    return int(64 + (q - 10) / 90.0 * (320 - 64))


def _scale_filters(resize: Optional[str]) -> list:
    filters = []
    if resize == "50pct":
        filters.append("scale=trunc(iw/4)*2:trunc(ih/4)*2")
    elif resize and resize.isdigit():
        n = int(resize)
        filters.append(
            f"scale='if(gt(iw,ih),min({n},iw),-2)':'if(gt(iw,ih),-2,min({n},ih))':flags=lanczos"
        )
    filters.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")  # dimensiones pares (H.264)
    return filters


def probe_duration(src: Path) -> Optional[float]:
    try:
        p = subprocess.run(
            [ffmpeg_exe(), "-hide_banner", "-i", str(src)],
            capture_output=True, text=True, errors="replace",
            creationflags=_NO_WINDOW, timeout=30,
        )
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", p.stderr)
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return None


def probe_streams(src: Path) -> Tuple[Optional[str], Optional[str]]:
    """Detecta (codec_video, codec_audio) en minúsculas usando FFmpeg."""
    try:
        p = subprocess.run(
            [ffmpeg_exe(), "-hide_banner", "-i", str(src)],
            capture_output=True, text=True, errors="replace",
            creationflags=_NO_WINDOW, timeout=20,
        )
        vm = re.search(r"Stream #\d+:\d+.*?: Video:\s*([a-zA-Z0-9_]+)", p.stderr)
        am = re.search(r"Stream #\d+:\d+.*?: Audio:\s*([a-zA-Z0-9_]+)", p.stderr)
        return (vm.group(1).lower() if vm else None, am.group(1).lower() if am else None)
    except Exception:
        return None, None


def detect_hw_h264_encoder() -> Optional[str]:
    """Detecta un encoder H.264 por GPU operativo (NVIDIA NVENC, Intel QSV o AMD AMF)."""
    global _HW_H264_CACHE, _HW_CHECKED
    if _HW_CHECKED:
        return _HW_H264_CACHE
    _HW_CHECKED = True
    try:
        enc_out = subprocess.run(
            [ffmpeg_exe(), "-hide_banner", "-encoders"],
            capture_output=True, text=True, errors="replace",
            creationflags=_NO_WINDOW, timeout=15,
        ).stdout
    except Exception:
        return None

    for candidate in ("h264_nvenc", "h264_qsv", "h264_amf"):
        if candidate not in enc_out:
            continue
        try:
            test = subprocess.run(
                [ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
                 "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
                 "-c:v", candidate, "-f", "null", "-"],
                capture_output=True, creationflags=_NO_WINDOW, timeout=8,
            )
            if test.returncode == 0:
                _HW_H264_CACHE = candidate
                return candidate
        except Exception:
            continue
    return None


def _run_ffmpeg(
    cmd: list,
    duration: Optional[float],
    cb: ProgressCb,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    if cancel_event and cancel_event.is_set():
        raise RuntimeError("Cancelado por el usuario")

    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW,
    )
    with _PROCS_LOCK:
        _ACTIVE_PROCS.add(proc)
    err_lines: list = []
    reader = threading.Thread(target=lambda: err_lines.extend(proc.stderr.readlines()), daemon=True)
    reader.start()
    last = 0.0
    cancelled = False
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if cancel_event and cancel_event.is_set():
                cancelled = True
                proc.terminate()
                break
            if cb and duration and (line.startswith("out_time_us=") or line.startswith("out_time_ms=")):
                now = time.perf_counter()
                if now - last < 0.2:
                    continue
                try:
                    us = int(line.split("=", 1)[1])
                except ValueError:
                    continue
                last = now
                cb(max(0.0, min(0.99, us / 1_000_000.0 / duration)))
        proc.wait()
        reader.join(timeout=3)
    finally:
        with _PROCS_LOCK:
            _ACTIVE_PROCS.discard(proc)

    if cancelled or (cancel_event and cancel_event.is_set()):
        raise RuntimeError("Cancelado por el usuario")
    if proc.returncode != 0:
        msgs = [l.strip() for l in err_lines if l.strip()]
        raise RuntimeError(msgs[-1] if msgs else f"FFmpeg terminó con código {proc.returncode}")


def _base_cmd(src: Path) -> list:
    return [ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
            "-progress", "pipe:1", "-nostats", "-i", str(src)]


def _tmp_out(out_path: Path) -> Path:
    return out_path.with_name(f"{out_path.stem}.__part__{out_path.suffix}")


def _h264_args(crf: str, hw_encoder: Optional[str]) -> list:
    if hw_encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", crf, "-pix_fmt", "yuv420p"]
    if hw_encoder == "h264_qsv":
        return ["-c:v", "h264_qsv", "-global_quality", crf, "-pix_fmt", "yuv420p"]
    if hw_encoder == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "balanced", "-qp_i", crf, "-qp_p", crf, "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-pix_fmt", "yuv420p"]


def _video_codec_args(code: str, q: int, hw_encoder: Optional[str] = None) -> list:
    crf, qv = str(_crf(q)), str(_qscale(q))
    x264 = _h264_args(crf, hw_encoder)
    aac = ["-c:a", "aac", "-b:a", "160k"]
    if code == "MP4":
        return x264 + aac + ["-movflags", "+faststart"]
    if code == "M4V":
        return x264 + aac + ["-movflags", "+faststart", "-f", "mp4"]
    if code == "MKV":
        return x264 + aac
    if code == "MOV":
        return x264 + aac + ["-movflags", "+faststart"]
    if code == "TS":
        return x264 + aac + ["-f", "mpegts"]
    if code == "3GP":
        return x264 + ["-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-ac", "2", "-f", "3gp"]
    if code == "WEBM":
        return ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", crf, "-deadline", "realtime",
                "-cpu-used", "6", "-row-mt", "1", "-pix_fmt", "yuv420p",
                "-c:a", "libopus", "-b:a", "128k"]
    if code == "AVI":
        return ["-c:v", "mpeg4", "-q:v", qv, "-c:a", "libmp3lame", "-b:a", "192k"]
    if code == "WMV":
        return ["-c:v", "wmv2", "-q:v", qv, "-c:a", "wmav2", "-b:a", "192k"]
    if code == "FLV":
        return ["-c:v", "flv", "-q:v", qv, "-c:a", "libmp3lame", "-ar", "44100", "-b:a", "128k"]
    if code == "MPG":
        return ["-c:v", "mpeg2video", "-q:v", qv, "-c:a", "mp2", "-b:a", "192k"]
    raise ValueError(f"Formato de video no soportado: {code}")


def _audio_codec_args(code: str, q: int) -> list:
    kb = _kbps(q)
    if code == "MP3":
        return ["-c:a", "libmp3lame", "-b:a", f"{kb}k"]
    if code == "WAV":
        return ["-c:a", "pcm_s16le"]
    if code == "FLAC":
        return ["-c:a", "flac"]
    if code == "AAC":
        return ["-c:a", "aac", "-b:a", f"{kb}k", "-f", "adts"]
    if code == "M4A":
        return ["-c:a", "aac", "-b:a", f"{kb}k"]
    if code == "OGG":
        return ["-c:a", "libvorbis", "-q:a", str(max(0, min(10, round(q / 10))))]
    if code == "OPUS":
        return ["-c:a", "libopus", "-b:a", f"{min(kb, 256)}k"]
    if code == "WMA":
        return ["-c:a", "wmav2", "-b:a", f"{kb}k"]
    if code == "AIFF":
        return ["-c:a", "pcm_s16be"]
    if code == "AC3":
        return ["-c:a", "ac3", "-b:a", f"{max(192, min(kb, 448))}k"]
    raise ValueError(f"Formato de audio no soportado: {code}")


def _finish(tmp: Path, out_path: Path) -> None:
    if not tmp.exists() or tmp.stat().st_size == 0:
        raise RuntimeError("FFmpeg no generó ningún archivo de salida")
    os.replace(tmp, out_path)


def convert_to_video(
    src: Path,
    out_path: Path,
    code: str,
    quality: int,
    resize: Optional[str],
    cb: ProgressCb = None,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    tmp = _tmp_out(out_path)
    duration = probe_duration(src)
    is_original = not resize or resize == "original"
    try:
        with _VIDEO_SEM:
            # Remux instantáneo sin recodificar si el video ya es H.264 + AAC y no cambia tamaño
            if is_original and code in ("MP4", "MKV", "MOV", "M4V"):
                v_codec, a_codec = probe_streams(src)
                if v_codec == "h264" and a_codec in (None, "aac"):
                    try:
                        remux_cmd = _base_cmd(src) + ["-map", "0:v:0", "-map", "0:a:0?", "-sn", "-c", "copy"]
                        if code in ("MP4", "MOV"):
                            remux_cmd += ["-movflags", "+faststart"]
                        elif code == "M4V":
                            remux_cmd += ["-movflags", "+faststart", "-f", "mp4"]
                        remux_cmd.append(str(tmp))
                        _run_ffmpeg(remux_cmd, duration, cb, cancel_event=cancel_event)
                        _finish(tmp, out_path)
                        return
                    except Exception:
                        if cancel_event and cancel_event.is_set():
                            raise
                        if tmp.exists():
                            tmp.unlink(missing_ok=True)

            # Codificación con GPU si está disponible (fallback automático a CPU libx264)
            hw_enc = detect_hw_h264_encoder() if code in ("MP4", "M4V", "MKV", "MOV", "TS", "3GP") else None
            if hw_enc:
                try:
                    cmd_hw = _base_cmd(src) + ["-map", "0:v:0", "-map", "0:a:0?", "-sn",
                                               "-vf", ",".join(_scale_filters(resize))]
                    cmd_hw += _video_codec_args(code, quality, hw_encoder=hw_enc) + [str(tmp)]
                    _run_ffmpeg(cmd_hw, duration, cb, cancel_event=cancel_event)
                    _finish(tmp, out_path)
                    return
                except Exception:
                    if cancel_event and cancel_event.is_set():
                        raise
                    if tmp.exists():
                        tmp.unlink(missing_ok=True)

            cmd = _base_cmd(src) + ["-map", "0:v:0", "-map", "0:a:0?", "-sn",
                                    "-vf", ",".join(_scale_filters(resize))]
            cmd += _video_codec_args(code, quality, hw_encoder=None) + [str(tmp)]
            _run_ffmpeg(cmd, duration, cb, cancel_event=cancel_event)
        _finish(tmp, out_path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def convert_to_gif(
    src: Path,
    out_path: Path,
    resize: Optional[str],
    cb: ProgressCb = None,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    width = int(resize) if resize and resize.isdigit() else 480
    vf = (f"fps=12,scale='min({width},iw)':-2:flags=lanczos,split[s0][s1];"
          "[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5")
    tmp = _tmp_out(out_path)
    try:
        with _VIDEO_SEM:
            cmd = _base_cmd(src) + ["-an", "-sn", "-vf", vf, "-loop", "0", str(tmp)]
            _run_ffmpeg(cmd, probe_duration(src), cb, cancel_event=cancel_event)
        _finish(tmp, out_path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def convert_to_audio(
    src: Path,
    out_path: Path,
    code: str,
    quality: int,
    cb: ProgressCb = None,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    tmp = _tmp_out(out_path)
    try:
        with _AUDIO_SEM:
            cmd = _base_cmd(src) + ["-vn", "-sn", "-map", "0:a:0"] + _audio_codec_args(code, quality) + [str(tmp)]
            _run_ffmpeg(cmd, probe_duration(src), cb, cancel_event=cancel_event)
        _finish(tmp, out_path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def video_thumb_data_url(path: Path, size: int = 96) -> str:
    for seek in ("1", "0"):
        try:
            p = subprocess.run(
                [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-ss", seek, "-i", str(path),
                 "-frames:v", "1", "-vf", f"scale={size * 2}:-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"],
                capture_output=True, creationflags=_NO_WINDOW, timeout=25,
            )
            if p.stdout:
                return "data:image/jpeg;base64," + base64.b64encode(p.stdout).decode("ascii")
        except Exception:
            continue
    return ""


# --------------------------------------------------------------------------
# Documentos (PyMuPDF)
# --------------------------------------------------------------------------
def _open_doc(src: Path):
    import pymupdf

    if src.suffix.lower() in (".txt", ".md"):
        return pymupdf.open(str(src), filetype="txt")
    return pymupdf.open(str(src))


def convert_document_text(src: Path, out_path: Path, code: str) -> str:
    """Convierte un documento a PDF/TXT/HTML/MD/CBZ. Devuelve texto descriptivo (páginas)."""
    doc = _open_doc(src)
    try:
        pages = len(doc)
        if code == "PDF":
            data = doc.tobytes(garbage=3, deflate=True) if doc.is_pdf else doc.convert_to_pdf()
            out_path.write_bytes(data)
        elif code == "TXT":
            text = "\n\n".join(p.get_text("text").strip() for p in doc)
            out_path.write_text(text, encoding="utf-8")
        elif code == "HTML":
            body = "\n".join(p.get_text("html") for p in doc)
            out_path.write_text(
                f'<!doctype html><html><head><meta charset="utf-8"><title>{src.stem}</title></head>'
                f"<body>{body}</body></html>", encoding="utf-8")
        elif code == "MD":
            try:
                import pymupdf4llm

                md = pymupdf4llm.to_markdown(doc)
            except Exception:
                md = "\n\n".join(p.get_text("text").strip() for p in doc)
            out_path.write_text(md, encoding="utf-8")
        elif code == "CBZ":
            import pymupdf

            zoom = 150 / 72.0
            with zipfile.ZipFile(out_path, "w", zipfile.ZIP_STORED) as z:
                for i, page in enumerate(doc, start=1):
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                    z.writestr(f"{i:04d}.png", pix.tobytes("png"))
        else:
            raise ValueError(f"Formato de documento no soportado: {code}")
        return f"{pages} pág."
    finally:
        doc.close()


def convert_document_images(src: Path, code: str, options, resolve_file: Callable[[str], Path],
                            resolve_dir: Callable[[str], Path]) -> Tuple[Path, str]:
    """Renderiza páginas a imagen. 1 página -> archivo; varias -> carpeta."""
    import pymupdf
    from PIL import Image

    from converter import OUTPUT_FORMATS as IMG, save_image_to_format

    ext = IMG[code]["ext"]
    opts = dataclasses.replace(options, target_format=code)
    doc = _open_doc(src)
    try:
        n = len(doc)
        zoom = 200 / 72.0
        if n == 0:
            raise ValueError("El documento no tiene páginas")

        def render(page) -> "Image.Image":
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

        if n == 1:
            out = resolve_file(ext)
            im = render(doc[0])
            w, h = save_image_to_format(im, out, opts)
            im.close()
            return out, f"{w}×{h}"

        out_dir = resolve_dir(f"{src.stem}_páginas")
        out_dir.mkdir(parents=True, exist_ok=True)
        for i, page in enumerate(doc, start=1):
            im = render(page)
            save_image_to_format(im, out_dir / f"{src.stem}_{i:03d}{ext}", opts)
            im.close()
        return out_dir, f"{n} págs."
    finally:
        doc.close()


def doc_thumb_data_url(path: Path, size: int = 96) -> str:
    try:
        import pymupdf

        doc = _open_doc(path)
        try:
            page = doc[0]
            zoom = (size * 2) / max(page.rect.width, page.rect.height, 1)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            return "data:image/jpeg;base64," + base64.b64encode(pix.tobytes("jpeg")).decode("ascii")
        finally:
            doc.close()
    except Exception:
        return ""


# --------------------------------------------------------------------------
# Archivos comprimidos
# --------------------------------------------------------------------------
def archive_stem(path: Path) -> str:
    name = path.name
    low = name.lower()
    for suf in ARCHIVE_INPUT_SUFFIXES:
        if low.endswith(suf):
            return name[: -len(suf)]
    return path.stem


def _validate_archive_member(dest: Path, member_name: str) -> None:
    """Protección contra Zip Slip: impide extraer rutas que escapen del directorio destino."""
    base = dest.resolve()
    target = (base / member_name).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"Ruta inválida en archivo comprimido: {member_name}") from exc


def _extract(src: Path, dest: Path) -> None:
    low = src.name.lower()
    if low.endswith(".7z"):
        import py7zr

        with py7zr.SevenZipFile(src, "r") as z:
            for member in z.getnames():
                _validate_archive_member(dest, member)
            z.extractall(path=dest)
    elif low.endswith(".zip"):
        with zipfile.ZipFile(src) as z:
            for member in z.namelist():
                _validate_archive_member(dest, member)
            z.extractall(dest)
    else:
        with tarfile.open(src) as t:
            t.extractall(dest, filter="data")


def _pack(folder: Path, out_path: Path, code: str) -> None:
    children = sorted(folder.iterdir())
    if code == "ZIP":
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for child in children:
                if child.is_dir():
                    for f in child.rglob("*"):
                        z.write(f, f.relative_to(folder).as_posix())
                else:
                    z.write(child, child.name)
    elif code == "7Z":
        import py7zr

        with py7zr.SevenZipFile(out_path, "w") as z:
            for child in children:
                z.writeall(child, arcname=child.name)
    else:
        mode = {"TAR": "w", "TAR.GZ": "w:gz", "TAR.BZ2": "w:bz2", "TAR.XZ": "w:xz"}[code]
        with tarfile.open(out_path, mode) as t:
            for child in children:
                t.add(child, arcname=child.name)


def convert_archive(src: Path, out_path: Path, code: str) -> None:
    tmp_out = out_path.with_name(f"{out_path.name}.__part__")
    with _ARCHIVE_SEM, tempfile.TemporaryDirectory(prefix="anything_convert_") as work:
        work_dir = Path(work)
        _extract(src, work_dir)
        try:
            _pack(work_dir, tmp_out, code)
            os.replace(tmp_out, out_path)
        finally:
            if tmp_out.exists():
                tmp_out.unlink(missing_ok=True)
