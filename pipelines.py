"""
Motor de Cadenas de Bloques (Pipelines) reutilizables para Anything Convert.
Permite encadenar pasos en secuencia:
  - convert       (formato, calidad, raw_mode)
  - resize        (preset: original, 3840, 1920, 1280, 800, 50pct)
  - rename        (pattern: {nombre}, {n}, {fecha}, {formato})
  - extract_audio (formato de audio extraído en paralelo desde videos)
  - merge_pdf     (unir todas las imágenes resultantes en 1 solo PDF)
  - pack          (empaquetar todas las salidas en ZIP / 7Z / TAR.GZ)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tarfile
import tempfile
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from converter import ConversionOptions, convert_batch, format_bytes
from engine import CATALOG, classify, convert_file, resolve_output


DEFAULT_PIPELINES: List[dict] = [
    {
        "id": "dng_web_zip",
        "name": "DNG / Fotos → Web ligero + ZIP",
        "description": "Redimensiona a 1920 px, convierte a WEBP (86%) y empaqueta todo en un ZIP.",
        "category": "image",
        "builtin": True,
        "steps": [
            {"type": "resize", "preset": "1920"},
            {"type": "convert", "format": "WEBP", "quality": 86, "raw_mode": "quality"},
            {"type": "pack", "format": "ZIP", "filename": "Fotos_Web"},
        ],
    },
    {
        "id": "fotos_pdf",
        "name": "Imágenes → PDF único optimizado",
        "description": "Redimensiona a 1920 px, optimiza a JPG (88%) y une todo en un solo PDF.",
        "category": "image",
        "builtin": True,
        "steps": [
            {"type": "resize", "preset": "1920"},
            {"type": "merge_pdf", "filename": "Documento_Unido"},
        ],
    },
    {
        "id": "video_pack",
        "name": "Video → MP4 + Audio MP3",
        "description": "Convierte el video a MP4 (88%) y además extrae su pista de audio a MP3.",
        "category": "video",
        "builtin": True,
        "steps": [
            {"type": "convert", "format": "MP4", "quality": 88},
            {"type": "extract_audio", "format": "MP3", "quality": 90},
        ],
    },
]


def load_pipelines(storage_path: Path) -> List[dict]:
    """Devuelve las cadenas predefinidas más las creadas por el usuario."""
    custom: List[dict] = []
    if storage_path.exists():
        try:
            raw = json.loads(storage_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                builtin_ids = {p["id"] for p in DEFAULT_PIPELINES}
                custom = [p for p in raw if isinstance(p, dict) and p.get("id") not in builtin_ids]
        except Exception:
            custom = []
    return [dict(p) for p in DEFAULT_PIPELINES] + custom


def save_pipelines(storage_path: Path, all_pipelines: List[dict]) -> None:
    builtin_ids = {p["id"] for p in DEFAULT_PIPELINES}
    custom = [p for p in all_pipelines if p.get("id") not in builtin_ids and not p.get("builtin")]
    storage_path.parent.mkdir(parents=True, exist_ok=True)
    storage_path.write_text(json.dumps(custom, indent=2, ensure_ascii=False), encoding="utf-8")


def upsert_pipeline(storage_path: Path, data: dict) -> dict:
    """Crea o actualiza una cadena personalizada."""
    existing = load_pipelines(storage_path)
    builtin_ids = {p["id"] for p in DEFAULT_PIPELINES}
    pid = str(data.get("id") or "").strip()
    if not pid or pid in builtin_ids:
        pid = f"pipe_{uuid.uuid4().hex[:8]}"

    steps = data.get("steps") or []
    clean_steps = [s for s in steps if isinstance(s, dict) and s.get("type")]
    record = {
        "id": pid,
        "name": str(data.get("name") or "Cadena personalizada").strip()[:80],
        "description": str(data.get("description") or "").strip()[:180],
        "category": str(data.get("category") or "any"),
        "builtin": False,
        "steps": clean_steps,
    }

    updated = [p for p in existing if p.get("id") != pid]
    updated.append(record)
    save_pipelines(storage_path, updated)
    return record


def delete_pipeline(storage_path: Path, pid: str) -> bool:
    builtin_ids = {p["id"] for p in DEFAULT_PIPELINES}
    if pid in builtin_ids:
        return False
    existing = load_pipelines(storage_path)
    remaining = [p for p in existing if p.get("id") != pid]
    if len(remaining) == len(existing):
        return False
    save_pipelines(storage_path, remaining)
    return True


def find_pipeline(storage_path: Path, pid: str) -> Optional[dict]:
    for p in load_pipelines(storage_path):
        if p.get("id") == pid:
            return p
    return None


def _sanitize_filename(name: str, fallback: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", (name or "").strip()).strip(" .")
    return cleaned or fallback


def _apply_rename_template(pattern: str, stem: str, index: int, fmt_ext: str) -> str:
    date_str = datetime.now().strftime("%Y%m%d")
    fmt_clean = fmt_ext.lstrip(".").lower()
    raw = (pattern or "{nombre}").format(
        nombre=stem,
        name=stem,
        n=f"{index:02d}",
        fecha=date_str,
        date=date_str,
        formato=fmt_clean,
        format=fmt_clean,
    )
    return _sanitize_filename(raw, f"{stem}_{index:02d}")


def _pack_files(files: Sequence[Path], out_path: Path, fmt: str) -> Path:
    fmt_u = fmt.upper()
    if fmt_u == "ZIP":
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for f in files:
                z.write(f, f.name)
    elif fmt_u == "7Z":
        import py7zr

        with py7zr.SevenZipFile(out_path, "w") as z:
            for f in files:
                z.write(f, f.name)
    else:
        mode = {"TAR": "w", "TAR.GZ": "w:gz", "TAR.BZ2": "w:bz2", "TAR.XZ": "w:xz"}.get(fmt_u, "w:gz")
        with tarfile.open(out_path, mode) as t:
            for f in files:
                t.add(f, arcname=f.name)
    return out_path


@dataclass
class PipelineResult:
    success: bool
    outputs: List[Path]
    elapsed_ms: float
    total_source_bytes: int
    total_output_bytes: int
    error: str = ""
    summary: str = ""


def run_pipeline(
    files: Sequence[Path],
    pipeline: dict,
    base_options: ConversionOptions,
    on_progress: Optional[Callable[[str, int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> PipelineResult:
    """Ejecuta todos los bloques de una cadena secuencialmente."""
    t0 = time.perf_counter()
    if not files:
        return PipelineResult(False, [], 0.0, 0, 0, "No hay archivos de entrada.")

    steps: List[dict] = pipeline.get("steps") or []
    resize_preset = base_options.resize_preset
    convert_step: Optional[dict] = None
    rename_step: Optional[dict] = None
    extract_audio_step: Optional[dict] = None
    merge_pdf_step: Optional[dict] = None
    pack_step: Optional[dict] = None

    for s in steps:
        stype = s.get("type")
        if stype == "resize":
            resize_preset = str(s.get("preset") or resize_preset)
        elif stype == "convert":
            convert_step = s
        elif stype == "rename":
            rename_step = s
        elif stype == "extract_audio":
            extract_audio_step = s
        elif stype == "merge_pdf":
            merge_pdf_step = s
        elif stype == "pack":
            pack_step = s

    total_src_bytes = 0
    for f in files:
        try:
            total_src_bytes += f.stat().st_size
        except OSError:
            pass

    dest_dir = base_options.output_dir if base_options.output_dir else files[0].parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    keep_intermediates = pack_step is None and merge_pdf_step is None

    total_units = max(1, len(files) * (2 if extract_audio_step else 1))
    done_units = 0
    final_outputs: List[Path] = []
    stage_files: List[Path] = []

    with tempfile.TemporaryDirectory(prefix="anything_pipe_") as work:
        work_dir = Path(work)
        target_dir = dest_dir if keep_intermediates else work_dir

        try:
            # Caso especial: Solo merge_pdf (sin convert previo) o con resize
            if merge_pdf_step is not None and convert_step is None:
                image_files = [f for f in files if classify(f) == "image"]
                if not image_files:
                    raise ValueError("El bloque 'Unir en PDF' requiere al menos una imagen.")
                pdf_name = _sanitize_filename(str(merge_pdf_step.get("filename") or "Documento_Unido"), "Documento_Unido")
                opts = ConversionOptions(
                    target_format="PDF",
                    quality=base_options.quality,
                    raw_mode=base_options.raw_mode,
                    resize_preset=resize_preset,
                    output_dir=target_dir,
                    overwrite=base_options.overwrite,
                    bg_color=base_options.bg_color,
                    merge_pdf=True,
                )
                if len(image_files) == 1:
                    res = convert_file(image_files[0], opts, progress_cb=None)
                    if not res.success or not res.output_path:
                        raise RuntimeError(res.error or "Error generando PDF")
                    desired = resolve_output(image_files[0], pdf_name, ".pdf", target_dir, base_options.overwrite)
                    if res.output_path.resolve() != desired.resolve():
                        os.replace(res.output_path, desired)
                    stage_files.append(desired)
                else:
                    res_list = convert_batch(image_files, opts, cancel_event=cancel_event)
                    res = res_list[0] if res_list else None
                    if not res or not res.success or not res.output_path:
                        raise RuntimeError(res.error if res else "Error uniendo PDF")
                    desired = resolve_output(image_files[0], pdf_name, ".pdf", target_dir, base_options.overwrite)
                    if res.output_path.resolve() != desired.resolve():
                        os.replace(res.output_path, desired)
                    stage_files.append(desired)
                if on_progress:
                    on_progress("PDF creado", total_units, total_units)
            else:
                # Paso principal de conversión/redimensionado por archivo
                for idx, src in enumerate(files, start=1):
                    if cancel_event and cancel_event.is_set():
                        return PipelineResult(False, [], (time.perf_counter() - t0) * 1000.0, total_src_bytes, 0, "Cancelado por el usuario")

                    cat = classify(src)
                    if cat is None:
                        continue

                    if convert_step:
                        fmt = str(convert_step.get("format") or "PNG").upper()
                        q = int(convert_step.get("quality") or base_options.quality)
                        raw_mode = str(convert_step.get("raw_mode") or base_options.raw_mode)
                    else:
                        fmt = CATALOG.get(src.suffix.upper().lstrip("."), {}).get("code") or (
                            "JPG" if cat == "image" else "MP4" if cat == "video" else "MP3"
                        )
                        q = base_options.quality
                        raw_mode = base_options.raw_mode

                    opts = ConversionOptions(
                        target_format=fmt,
                        quality=q,
                        lossless=base_options.lossless,
                        raw_mode=raw_mode,
                        resize_preset=resize_preset,
                        svg_mode=base_options.svg_mode,
                        output_dir=target_dir,
                        overwrite=base_options.overwrite,
                        bg_color=base_options.bg_color,
                    )
                    res = convert_file(src, opts)
                    if not res.success or not res.output_path:
                        raise RuntimeError(f"{src.name}: {res.error}")

                    out_file = res.output_path
                    if rename_step and out_file.is_file():
                        new_stem = _apply_rename_template(
                            str(rename_step.get("pattern") or "{nombre}_{n}"),
                            src.stem,
                            idx,
                            out_file.suffix,
                        )
                        renamed = resolve_output(src, new_stem, out_file.suffix, target_dir, base_options.overwrite)
                        if out_file.resolve() != renamed.resolve():
                            os.replace(out_file, renamed)
                            out_file = renamed

                    stage_files.append(out_file)
                    done_units += 1
                    if on_progress:
                        on_progress(f"Convertido {out_file.name}", done_units, total_units)

                    # Bloque paralelo opcional: extraer audio de video
                    if extract_audio_step and cat == "video":
                        if cancel_event and cancel_event.is_set():
                            return PipelineResult(False, [], (time.perf_counter() - t0) * 1000.0, total_src_bytes, 0, "Cancelado por el usuario")
                        afmt = str(extract_audio_step.get("format") or "MP3").upper()
                        aq = int(extract_audio_step.get("quality") or 90)
                        aopts = ConversionOptions(
                            target_format=afmt,
                            quality=aq,
                            output_dir=target_dir,
                            overwrite=base_options.overwrite,
                        )
                        ares = convert_file(src, aopts)
                        if ares.success and ares.output_path:
                            aout = ares.output_path
                            if rename_step and aout.is_file():
                                new_stem = _apply_rename_template(
                                    str(rename_step.get("pattern") or "{nombre}_{n}"),
                                    src.stem,
                                    idx,
                                    aout.suffix,
                                )
                                renamed_a = resolve_output(src, new_stem, aout.suffix, target_dir, base_options.overwrite)
                                if aout.resolve() != renamed_a.resolve():
                                    os.replace(aout, renamed_a)
                                    aout = renamed_a
                            stage_files.append(aout)
                        done_units += 1
                        if on_progress:
                            on_progress(f"Audio extraído de {src.name}", done_units, total_units)

                # Si había convert + merge_pdf
                if merge_pdf_step is not None and stage_files:
                    imgs = [f for f in stage_files if f.is_file() and classify(f) == "image"]
                    if imgs:
                        pdf_name = _sanitize_filename(str(merge_pdf_step.get("filename") or "Documento_Unido"), "Documento_Unido")
                        m_opts = ConversionOptions(
                            target_format="PDF",
                            quality=base_options.quality,
                            resize_preset="original",
                            output_dir=work_dir if pack_step else dest_dir,
                            overwrite=base_options.overwrite,
                            bg_color=base_options.bg_color,
                            merge_pdf=True,
                        )
                        res_list = convert_batch(imgs, m_opts, cancel_event=cancel_event)
                        if res_list and res_list[0].success and res_list[0].output_path:
                            pdf_out = resolve_output(imgs[0], pdf_name, ".pdf", work_dir if pack_step else dest_dir, base_options.overwrite)
                            if res_list[0].output_path.resolve() != pdf_out.resolve():
                                os.replace(res_list[0].output_path, pdf_out)
                            stage_files = [pdf_out]

            # Paso final: empaquetar en ZIP / 7Z / TAR.GZ
            if pack_step is not None:
                pfmt = str(pack_step.get("format") or "ZIP").upper()
                pname = _sanitize_filename(str(pack_step.get("filename") or "Lote_Convertido"), "Lote_Convertido")
                ext = CATALOG.get(pfmt, {}).get("ext") or ".zip"
                pack_out = resolve_output(files[0], pname, ext, dest_dir, base_options.overwrite)
                flat_files: List[Path] = []
                for sf in stage_files:
                    if sf.is_file():
                        flat_files.append(sf)
                    elif sf.is_dir():
                        flat_files.extend([x for x in sf.rglob("*") if x.is_file()])
                _pack_files(flat_files, pack_out, pfmt)
                final_outputs = [pack_out]
            elif merge_pdf_step is not None and not keep_intermediates:
                for sf in stage_files:
                    dst = resolve_output(files[0], sf.stem, sf.suffix, dest_dir, base_options.overwrite)
                    shutil.move(str(sf), str(dst))
                    final_outputs.append(dst)
            else:
                final_outputs = stage_files

            out_bytes = sum(f.stat().st_size for f in final_outputs if f.exists() and f.is_file())
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            summary = f"Cadena '{pipeline.get('name', '')}': {len(final_outputs)} salida(s) en {elapsed_ms:.0f} ms ({format_bytes(out_bytes)})"
            return PipelineResult(True, final_outputs, elapsed_ms, total_src_bytes, out_bytes, "", summary)
        except Exception as exc:
            return PipelineResult(False, [], (time.perf_counter() - t0) * 1000.0, total_src_bytes, 0, str(exc))
