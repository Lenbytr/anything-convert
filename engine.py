"""
Anything Convert — motor universal por categorías: Imagen, Video, Audio, Documento y Comprimido.
Despacha cada archivo al códec adecuado y expone el catálogo de formatos a la interfaz.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence

import media_codecs as mc
from converter import (
    OUTPUT_FORMATS as IMG_FORMATS,
    RAW_EXTENSIONS,
    SUPPORTED_INPUT_EXTENSIONS as IMG_INPUTS,
    ConversionOptions,
    ConversionResult,
    convert_single_file as convert_image_file,
    format_bytes,
    make_thumbnail_data_url as image_thumbnail,
    parse_hex_color,
)

CATEGORIES = ["image", "video", "audio", "document", "archive"]

VIDEO_EXT = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".wmv", ".flv", ".m4v", ".mpg", ".mpeg",
             ".3gp", ".ts", ".mts", ".m2ts", ".vob", ".ogv"}
AUDIO_EXT = {".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".aiff", ".aif",
             ".ac3", ".mka", ".amr"}
DOC_EXT = {".pdf", ".epub", ".mobi", ".fb2", ".xps", ".oxps", ".cbz", ".txt", ".md", ".html", ".htm"}
TEXT_LIKE_EXT = {".txt", ".md", ".html", ".htm"}  # no se recogen al explorar carpetas completas

GROUP_LABELS = {"web": "Web y foto", "vector": "Vector y diseño", "raw": "RAW",
                "3d": "3D y HDR", "retro": "Íconos y retro"}
FEATURED_IMAGE = ["PNG", "JPG", "WEBP", "AVIF", "HEIC", "SVG", "PSD", "TIFF", "ICO", "GIF", "DNG", "JXL"]
DEFAULTS = {"image": "PNG", "video": "MP4", "audio": "MP3", "document": "PDF", "archive": "ZIP"}
SHELF_EXTRAS = {"image": ["PDF"], "video": ["GIF"], "audio": [], "document": ["PNG", "JPG"], "archive": []}

# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------
CATALOG: Dict[str, dict] = {}


def _add(code: str, ext: str, category: str, group: str, desc: str, lossy: bool = False, featured: bool = True):
    CATALOG[code] = dict(code=code, ext=ext, category=category, group=group, desc=desc,
                         lossy=lossy, featured=featured)


for _code in FEATURED_IMAGE:
    _m = IMG_FORMATS[_code]
    _add(_code, _m["ext"], "image", GROUP_LABELS[_m["cat"]], _m["desc"], _m["lossy"], True)
for _code, _m in IMG_FORMATS.items():
    if _code == "PDF" or _code in CATALOG:
        continue
    _add(_code, _m["ext"], "image", GROUP_LABELS[_m["cat"]], _m["desc"], _m["lossy"], False)
for _code, (_ext, _desc) in mc.VIDEO_FORMATS.items():
    _add(_code, _ext, "video", "Video", _desc, True)
for _code, (_ext, _desc) in mc.AUDIO_FORMATS.items():
    _add(_code, _ext, "audio", "Audio", _desc, _code in ("MP3", "AAC", "M4A", "OGG", "OPUS", "WMA", "AC3"))
for _code, (_ext, _desc) in mc.DOCUMENT_FORMATS.items():
    _add(_code, _ext, "document", "Documento", _desc)
for _code, (_ext, _desc) in mc.ARCHIVE_FORMATS.items():
    _add(_code, _ext, "archive", "Comprimido", _desc)


def _codes(category: str) -> List[str]:
    return [c for c, m in CATALOG.items() if m["category"] == category]


COMPAT: Dict[str, List[str]] = {
    "image": _codes("image") + ["PDF"],
    "video": _codes("video") + _codes("audio") + ["GIF"],
    "audio": _codes("audio"),
    "document": _codes("document") + ["PNG", "JPG", "WEBP", "TIFF", "SVG"],
    "archive": _codes("archive"),
}

ALL_INPUT_EXTENSIONS = (IMG_INPUTS | VIDEO_EXT | AUDIO_EXT | DOC_EXT
                        | {".zip", ".7z", ".tar", ".tgz", ".tbz2", ".tbz", ".txz"})


def catalog_payload() -> dict:
    return {
        "formats": list(CATALOG.values()),
        "compat": COMPAT,
        "defaults": DEFAULTS,
        "extras": SHELF_EXTRAS,
    }


def dump_catalog_js(path: Path) -> None:
    path.write_text("window.__CATALOG__ = " + json.dumps(catalog_payload(), ensure_ascii=False) + ";\n",
                    encoding="utf-8")


# ---------------------------------------------------------------------------
# Clasificación y recolección
# ---------------------------------------------------------------------------
def is_archive_name(name: str) -> bool:
    low = name.lower()
    return any(low.endswith(s) for s in mc.ARCHIVE_INPUT_SUFFIXES)


def classify(path: Path) -> Optional[str]:
    if is_archive_name(path.name):
        return "archive"
    ext = path.suffix.lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in DOC_EXT:
        return "document"
    if ext in IMG_INPUTS:
        return "image"
    return None


def badge_kind(path: Path) -> str:
    cat = classify(path) or "image"
    if cat == "image":
        if path.suffix.lower() in RAW_EXTENSIONS:
            return "raw"
        if path.suffix.lower() in (".svg", ".svgz", ".psd", ".psb", ".eps", ".ps"):
            return "vector"
    return cat


def collect_files(paths: Iterable[str | Path]) -> List[Path]:
    found: List[Path] = []
    seen: set = set()

    def add(p: Path) -> None:
        r = p.resolve()
        if r not in seen:
            seen.add(r)
            found.append(p)

    for raw in paths:
        p = Path(str(raw).strip().strip('"'))
        if not p.exists():
            continue
        if p.is_file():
            if classify(p):
                add(p)
        elif p.is_dir():
            for root, _, files in os.walk(p):
                for fname in sorted(files):
                    fp = Path(root) / fname
                    if classify(fp) and fp.suffix.lower() not in TEXT_LIKE_EXT:
                        add(fp)
    return found


def file_dialog_types() -> tuple:
    def spec(label: str, exts: Iterable[str]) -> str:
        return f"{label} ({';'.join('*' + e for e in sorted(exts))})"

    return (
        spec("Todos los archivos compatibles", ALL_INPUT_EXTENSIONS),
        spec("Imágenes y RAW", IMG_INPUTS - {".pdf", ".xps"}),
        spec("Video", VIDEO_EXT),
        spec("Audio", AUDIO_EXT),
        spec("Documentos", DOC_EXT),
        spec("Comprimidos", {".zip", ".7z", ".tar", ".tgz", ".tbz2", ".txz"}),
        "Todos los archivos (*.*)",
    )


# ---------------------------------------------------------------------------
# Rutas de salida
# ---------------------------------------------------------------------------
def resolve_output(src: Path, stem: str, ext: str, out_dir: Optional[Path], overwrite: bool) -> Path:
    dest = out_dir if out_dir is not None else src.parent
    dest.mkdir(parents=True, exist_ok=True)
    cand = dest / f"{stem}{ext}"
    try:
        same = cand.exists() and cand.resolve() == src.resolve()
    except OSError:
        same = False
    if overwrite and not same:
        return cand
    if not cand.exists():
        return cand
    base = f"{stem}_conv" if same else stem
    cand = dest / f"{base}{ext}"
    n = 1
    while cand.exists():
        cand = dest / f"{base} ({n}){ext}"
        n += 1
    return cand


def _size_of(path: Path) -> int:
    if path.is_dir():
        return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return path.stat().st_size


# ---------------------------------------------------------------------------
# Conversión universal
# ---------------------------------------------------------------------------
def convert_file(src: Path, options: ConversionOptions,
                 progress_cb: Optional[Callable[[float], None]] = None,
                 cancel_event=None) -> ConversionResult:
    t0 = time.perf_counter()
    code = options.target_format.upper()
    try:
        src_bytes = src.stat().st_size
    except OSError:
        src_bytes = 0

    def fail(msg: str) -> ConversionResult:
        return ConversionResult(src, None, False, (time.perf_counter() - t0) * 1000.0,
                                src_bytes, 0, "", msg)

    kind = classify(src)
    if kind is None:
        return fail("Formato de archivo no compatible")
    if code not in CATALOG:
        return fail(f"Formato destino desconocido: {code}")
    if code not in COMPAT[kind]:
        return fail(f"No se puede convertir {src.suffix.upper().lstrip('.')} a {code}")

    try:
        if kind == "image":
            return convert_image_file(src, options)

        meta = CATALOG[code]
        ext = meta["ext"]
        out_dir, overwrite = options.output_dir, options.overwrite
        stem = mc.archive_stem(src) if kind == "archive" else src.stem
        quality = int(options.quality)
        resize = options.resize_preset
        decoder = ""
        dims = ""

        if kind in ("video", "audio"):
            out = resolve_output(src, stem, ext, out_dir, overwrite)
            if code == "GIF":
                mc.convert_to_gif(src, out, resize, progress_cb, cancel_event=cancel_event)
            elif code in mc.AUDIO_FORMATS:
                mc.convert_to_audio(src, out, code, quality, progress_cb, cancel_event=cancel_event)
            else:
                mc.convert_to_video(src, out, code, quality, resize, progress_cb, cancel_event=cancel_event)
            decoder, dims = "FFmpeg", code

        elif kind == "document":
            if code in mc.DOCUMENT_FORMATS:
                out = resolve_output(src, stem, ext, out_dir, overwrite)
                dims = mc.convert_document_text(src, out, code)
            else:
                out, dims = mc.convert_document_images(
                    src, code, options,
                    resolve_file=lambda e: resolve_output(src, stem, e, out_dir, overwrite),
                    resolve_dir=lambda name: resolve_output(src, name, "", out_dir, overwrite),
                )
            decoder = "PyMuPDF"

        else:  # archive
            out = resolve_output(src, stem, ext, out_dir, overwrite)
            mc.convert_archive(src, out, code)
            decoder, dims = "Archive", code

        return ConversionResult(src, out, True, (time.perf_counter() - t0) * 1000.0,
                                src_bytes, _size_of(out), dims, "", decoder)
    except Exception as exc:
        return fail(str(exc))


def make_thumbnail(path: Path, size: int = 96) -> str:
    kind = classify(path)
    if kind == "image":
        return image_thumbnail(path, size)
    if kind == "video":
        return mc.video_thumb_data_url(path, size)
    if kind == "document":
        return mc.doc_thumb_data_url(path, size)
    return ""


# ---------------------------------------------------------------------------
# CLI (menú contextual de Windows)
# ---------------------------------------------------------------------------
def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Anything Convert — conversor universal local")
    parser.add_argument("inputs", nargs="*")
    parser.add_argument("-f", "--format", default="PNG", type=str.upper)
    parser.add_argument("-q", "--quality", type=int, default=92)
    parser.add_argument("--raw-mode", choices=["quality", "turbo"], default="quality")
    parser.add_argument("-o", "--output-dir", default=None)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--dump-catalog", default=None, help="Escribe catalog.js en la ruta indicada")
    args = parser.parse_args(argv)

    if args.dump_catalog:
        dump_catalog_js(Path(args.dump_catalog))
        return 0
    if not args.inputs:
        parser.error("Indica al menos un archivo")

    files = collect_files(args.inputs)
    if not files:
        if not args.quiet:
            print("No se encontraron archivos compatibles.")
        return 1

    opts = ConversionOptions(target_format=args.format, quality=args.quality, raw_mode=args.raw_mode,
                             output_dir=Path(args.output_dir) if args.output_dir else None)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda f: convert_file(f, opts), files))
    ok = sum(1 for r in results if r.success)
    if not args.quiet:
        for r in results:
            if r.success and r.output_path:
                print(f"[OK] {r.source_path.name} -> {r.output_path.name} ({r.elapsed_ms:.0f} ms)")
            else:
                print(f"[ERROR] {r.source_path.name}: {r.error}", file=sys.stderr)
    return 0 if ok == len(results) else 2


if __name__ == "__main__":
    raise SystemExit(run_cli())
