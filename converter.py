"""
Motor Universal de Conversión Local de FlashImg Liquid.
Soporta +80 extensiones de entrada y 38 formatos de salida estilo Convertio,
con procesamiento multihilo local en C++ / Rust / Pillow SIMD.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import io
import os
from pathlib import Path
import sys
import threading
import time
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageOps
import pillow_heif

from extra_codecs import (
    read_cur,
    read_document_page,
    read_exr,
    read_hdr,
    read_jxl,
    read_psd,
    read_svg,
    read_wbmp,
    write_cur,
    write_exr,
    write_hdr,
    write_jxl,
    write_linear_dng,
    write_pfm,
    write_psd,
    write_ras,
    write_svg,
    write_wbmp,
    write_xpm,
)

pillow_heif.register_heif_opener()

try:
    import rawpy
except ImportError:
    rawpy = None

try:
    import tifffile
except ImportError:
    tifffile = None


# --------------------------------------------------------------------------
# Catálogo Completo de Formatos (Entrada y Salida estilo Convertio)
# --------------------------------------------------------------------------
RAW_EXTENSIONS = {
    ".dng", ".cr2", ".cr3", ".nef", ".nrw", ".arw", ".srf", ".sr2",
    ".raf", ".orf", ".rw2", ".pef", ".srw", ".3fr", ".fff", ".iiq",
    ".erf", ".kdc", ".dcr", ".mos", ".mef", ".mrw", ".x3f", ".bay",
    ".cap", ".raw", ".rwl",
}

VECTOR_DOC_EXTENSIONS = {
    ".svg", ".svgz", ".pdf", ".eps", ".ps", ".xps", ".psd", ".psb", ".emf", ".wmf",
}

STANDARD_EXTENSIONS = {
    ".png", ".apng", ".jpg", ".jpeg", ".jpe", ".jfif", ".mpo",
    ".webp", ".avif", ".avifs", ".heic", ".heif", ".hif",
    ".jxl", ".jp2", ".j2k", ".jpf", ".jpx", ".jpc", ".j2c", ".qoi",
    ".bmp", ".dib", ".tiff", ".tif", ".gif",
    ".ico", ".icns", ".cur",
    ".dds", ".tga", ".icb", ".vda", ".vst", ".blp",
    ".exr", ".hdr", ".rgbe", ".pic", ".pfm",
    ".pcx", ".ppm", ".pgm", ".pbm", ".pnm",
    ".xbm", ".xpm", ".wbmp",
    ".sgi", ".rgb", ".rgba", ".bw", ".ras", ".sun",
    ".im", ".msp", ".palm", ".pcd", ".fli", ".flc", ".ftex",
}

SUPPORTED_INPUT_EXTENSIONS = RAW_EXTENSIONS | VECTOR_DOC_EXTENSIONS | STANDARD_EXTENSIONS

# 38 Formatos de salida organizados por categorías para el selector Liquid Glass
OUTPUT_FORMATS: Dict[str, dict] = {
    # 1. Populares & Web
    "PNG":  {"ext": ".png",  "pil": "PNG",  "lossy": False, "alpha": True,  "cat": "web",    "desc": "Imagen sin pérdida + Alfa"},
    "JPG":  {"ext": ".jpg",  "pil": "JPEG", "lossy": True,  "alpha": False, "cat": "web",    "desc": "Fotografía universal JPEG"},
    "WEBP": {"ext": ".webp", "pil": "WEBP", "lossy": True,  "alpha": True,  "cat": "web",    "desc": "Formato Web ultraligero"},
    "AVIF": {"ext": ".avif", "pil": "AVIF", "lossy": True,  "alpha": True,  "cat": "web",    "desc": "Compresión AV1 de nueva gen."},
    "HEIC": {"ext": ".heic", "pil": "HEIF", "lossy": True,  "alpha": True,  "cat": "web",    "desc": "Alta eficiencia Apple HEIF"},
    "JXL":  {"ext": ".jxl",  "pil": "@JXL", "lossy": True,  "alpha": True,  "cat": "web",    "desc": "JPEG XL próxima generación"},
    "GIF":  {"ext": ".gif",  "pil": "GIF",  "lossy": False, "alpha": True,  "cat": "web",    "desc": "CompuServe GIF"},
    "BMP":  {"ext": ".bmp",  "pil": "BMP",  "lossy": False, "alpha": False, "cat": "web",    "desc": "Mapa de bits de Windows"},
    "TIFF": {"ext": ".tiff", "pil": "TIFF", "lossy": False, "alpha": True,  "cat": "web",    "desc": "TIFF sin pérdida estudio"},
    "JP2":  {"ext": ".jp2",  "pil": "JPEG2000", "lossy": False, "alpha": True, "cat": "web", "desc": "JPEG 2000 Wavelet"},
    "APNG": {"ext": ".apng", "pil": "PNG",  "lossy": False, "alpha": True,  "cat": "web",    "desc": "Animated / Portable PNG"},
    "QOI":  {"ext": ".qoi",  "pil": "QOI",  "lossy": False, "alpha": True,  "cat": "web",    "desc": "Quite OK Image ultrarrápido"},

    # 2. Vector & Diseño
    "SVG":  {"ext": ".svg",  "pil": "@SVG", "lossy": False, "alpha": True,  "cat": "vector", "desc": "Gráfico Vectorial Escalable"},
    "PSD":  {"ext": ".psd",  "pil": "@PSD", "lossy": False, "alpha": True,  "cat": "vector", "desc": "Documento Adobe Photoshop"},
    "PDF":  {"ext": ".pdf",  "pil": "PDF",  "lossy": False, "alpha": False, "cat": "vector", "desc": "Documento PDF (300 DPI)"},
    "EPS":  {"ext": ".eps",  "pil": "EPS",  "lossy": False, "alpha": False, "cat": "vector", "desc": "Encapsulated PostScript"},

    # 3. Fotografía RAW
    "DNG":  {"ext": ".dng",  "pil": "@DNG", "lossy": False, "alpha": False, "cat": "raw",    "desc": "Adobe Digital Negative"},

    # 4. 3D, Texturas & HDR
    "DDS":  {"ext": ".dds",  "pil": "DDS",  "lossy": False, "alpha": True,  "cat": "3d",     "desc": "DirectDraw Surface Textura"},
    "TGA":  {"ext": ".tga",  "pil": "TGA",  "lossy": False, "alpha": True,  "cat": "3d",     "desc": "Truevision Targa"},
    "EXR":  {"ext": ".exr",  "pil": "@EXR", "lossy": False, "alpha": True,  "cat": "3d",     "desc": "OpenEXR 32-bit VFX HDR"},
    "HDR":  {"ext": ".hdr",  "pil": "@HDR", "lossy": False, "alpha": False, "cat": "3d",     "desc": "Radiance RGBE HDR"},
    "PFM":  {"ext": ".pfm",  "pil": "@PFM", "lossy": False, "alpha": False, "cat": "3d",     "desc": "Portable FloatMap HDR"},
    "BLP":  {"ext": ".blp",  "pil": "BLP",  "lossy": False, "alpha": True,  "cat": "3d",     "desc": "Blizzard Game Texture"},

    # 5. Íconos & Sistema / Retro
    "ICO":  {"ext": ".ico",  "pil": "ICO",  "lossy": False, "alpha": True,  "cat": "retro",  "desc": "Ícono Windows multi-tamaño"},
    "ICNS": {"ext": ".icns", "pil": "ICNS", "lossy": False, "alpha": True,  "cat": "retro",  "desc": "Ícono Apple macOS"},
    "CUR":  {"ext": ".cur",  "pil": "@CUR", "lossy": False, "alpha": True,  "cat": "retro",  "desc": "Cursor de ratón Windows"},
    "PCX":  {"ext": ".pcx",  "pil": "PCX",  "lossy": False, "alpha": False, "cat": "retro",  "desc": "ZSoft Paintbrush PCX"},
    "PPM":  {"ext": ".ppm",  "pil": "PPM",  "lossy": False, "alpha": False, "cat": "retro",  "desc": "Portable Pixmap Color"},
    "PGM":  {"ext": ".pgm",  "pil": "PPM",  "lossy": False, "alpha": False, "cat": "retro",  "desc": "Portable Graymap Escala"},
    "PBM":  {"ext": ".pbm",  "pil": "PPM",  "lossy": False, "alpha": False, "cat": "retro",  "desc": "Portable Bitmap 1-bit"},
    "PNM":  {"ext": ".pnm",  "pil": "PPM",  "lossy": False, "alpha": False, "cat": "retro",  "desc": "Portable Any Map Netpbm"},
    "XBM":  {"ext": ".xbm",  "pil": "XBM",  "lossy": False, "alpha": False, "cat": "retro",  "desc": "X11 Window Bitmap"},
    "XPM":  {"ext": ".xpm",  "pil": "@XPM", "lossy": False, "alpha": False, "cat": "retro",  "desc": "X11 Window Pixmap"},
    "WBMP": {"ext": ".wbmp", "pil": "@WBMP","lossy": False, "alpha": False, "cat": "retro",  "desc": "Wireless Bitmap Móvil"},
    "SGI":  {"ext": ".sgi",  "pil": "SGI",  "lossy": False, "alpha": True,  "cat": "retro",  "desc": "Silicon Graphics Image"},
    "RGB":  {"ext": ".rgb",  "pil": "SGI",  "lossy": False, "alpha": True,  "cat": "retro",  "desc": "Raw SGI RGB"},
    "RAS":  {"ext": ".ras",  "pil": "@RAS", "lossy": False, "alpha": False, "cat": "retro",  "desc": "Sun Raster Graphic"},
    "MSP":  {"ext": ".msp",  "pil": "MSP",  "lossy": False, "alpha": False, "cat": "retro",  "desc": "Microsoft Paint Classic"},
}

_RAW_SEMAPHORE = threading.Semaphore(max(2, min(4, (os.cpu_count() or 4) // 2)))


@dataclass
class ConversionOptions:
    target_format: str = "PNG"
    quality: int = 92
    lossless: bool = False
    raw_mode: str = "quality"  # "quality" | "turbo"
    raw_auto_bright: bool = True
    resize_preset: str = "original"  # "original", "3840", "1920", "1280", "800", "50pct"
    svg_mode: str = "trace_color"  # "trace_color" | "trace_bw" | "embed"
    output_dir: Optional[Path] = None
    overwrite: bool = False
    bg_color: Tuple[int, int, int] = (255, 255, 255)
    keep_exif: bool = False
    merge_pdf: bool = False


@dataclass
class ConversionResult:
    source_path: Path
    output_path: Optional[Path]
    success: bool
    elapsed_ms: float
    source_bytes: int = 0
    output_bytes: int = 0
    dimensions: str = ""
    error: str = ""
    used_decoder: str = ""


def parse_hex_color(hex_str: str) -> Tuple[int, int, int]:
    s = (hex_str or "#FFFFFF").strip().lstrip("#")
    if len(s) == 6:
        try:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
        except ValueError:
            pass
    return (255, 255, 255)


def classify_extension(ext_with_dot: str) -> str:
    e = ext_with_dot.lower()
    if e in RAW_EXTENSIONS:
        return "raw"
    if e in VECTOR_DOC_EXTENSIONS:
        return "vector"
    return "image"


def collect_image_files(paths: Iterable[str | Path]) -> List[Path]:
    found: List[Path] = []
    seen: set[Path] = set()

    for raw_p in paths:
        p = Path(str(raw_p).strip().strip('"'))
        if not p.exists():
            continue
        if p.is_file():
            if p.suffix.lower() in SUPPORTED_INPUT_EXTENSIONS:
                resolved = p.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(p)
        elif p.is_dir():
            for root, _, files in os.walk(p):
                root_path = Path(root)
                for fname in sorted(files):
                    fpath = root_path / fname
                    if fpath.suffix.lower() in SUPPORTED_INPUT_EXTENSIONS:
                        resolved = fpath.resolve()
                        if resolved not in seen:
                            seen.add(resolved)
                            found.append(fpath)
    return found


def format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _resolve_output_path(
    source_path: Path,
    ext: str,
    output_dir: Optional[Path],
    overwrite: bool,
) -> Path:
    dest_dir = output_dir if output_dir is not None else source_path.parent
    dest_dir.mkdir(parents=True, exist_ok=True)
    candidate = dest_dir / f"{source_path.stem}{ext}"

    try:
        same_as_source = candidate.exists() and candidate.resolve() == source_path.resolve()
    except OSError:
        same_as_source = False

    if overwrite and not same_as_source:
        return candidate
    if not candidate.exists() and not same_as_source:
        return candidate

    base_stem = f"{source_path.stem}_conv" if same_as_source else source_path.stem
    candidate = dest_dir / f"{base_stem}{ext}"
    if not candidate.exists():
        return candidate

    counter = 1
    while True:
        candidate = dest_dir / f"{base_stem} ({counter}){ext}"
        if not candidate.exists():
            return candidate
        counter += 1


# --------------------------------------------------------------------------
# Decodificación Universal (+80 formatos de entrada)
# --------------------------------------------------------------------------
def _normalize_array_to_uint8_rgb(arr: np.ndarray, apply_srgb_gamma: bool = False) -> Image.Image:
    if arr.ndim == 2:
        arr = np.stack([arr, arr, arr], axis=-1)
    elif arr.ndim == 3 and arr.shape[2] > 3:
        arr = arr[:, :, :3]

    if arr.dtype == np.uint8:
        return Image.fromarray(arr, mode="RGB")

    arr_f = arr.astype(np.float32)
    if np.issubdtype(arr.dtype, np.floating):
        max_val = float(np.percentile(arr_f, 99.9)) if arr_f.size else 1.0
        norm = np.clip(arr_f / max(1e-5, max_val), 0.0, 1.0)
        apply_srgb_gamma = True
    else:
        max_possible = float(np.iinfo(arr.dtype).max)
        actual_max = float(arr_f.max()) if arr_f.size else max_possible
        if 0 < actual_max < max_possible * 0.30:
            denom = max(1.0, float(np.percentile(arr_f, 99.95)))
        else:
            denom = max_possible
        norm = np.clip(arr_f / denom, 0.0, 1.0)

    if apply_srgb_gamma:
        norm = np.where(
            norm <= 0.0031308,
            norm * 12.92,
            1.055 * np.power(np.clip(norm, 0.0031308, 1.0), 1.0 / 2.4) - 0.055,
        )

    out8 = np.clip(norm * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out8, mode="RGB")


def _apply_tiff_orientation(im: Image.Image, orientation: int) -> Image.Image:
    if orientation == 2:
        return ImageOps.mirror(im)
    if orientation == 3:
        return im.rotate(180, expand=True)
    if orientation == 4:
        return ImageOps.flip(im)
    if orientation == 5:
        return ImageOps.mirror(im.rotate(270, expand=True))
    if orientation == 6:
        return im.rotate(270, expand=True)
    if orientation == 7:
        return ImageOps.mirror(im.rotate(90, expand=True))
    if orientation == 8:
        return im.rotate(90, expand=True)
    return im


def _extract_embedded_dng_preview(path: Path, min_long_edge: int = 0) -> Optional[Image.Image]:
    if rawpy is not None:
        try:
            with rawpy.imread(str(path)) as raw:
                thumb = raw.extract_thumb()
                if thumb.format == rawpy.ThumbFormat.JPEG:
                    im = Image.open(io.BytesIO(thumb.data))
                    im.load()
                    im = ImageOps.exif_transpose(im)
                    if max(im.size) >= min_long_edge:
                        return im
                elif thumb.format == rawpy.ThumbFormat.BITMAP:
                    im = Image.fromarray(thumb.data)
                    if max(im.size) >= min_long_edge:
                        return im
        except Exception:
            pass
    return None


def _decode_dng_with_tifffile(path: Path) -> Optional[Image.Image]:
    if tifffile is None:
        return None
    try:
        with tifffile.TiffFile(str(path)) as tif:
            candidates = []

            def collect_pages(pages):
                for page in pages:
                    try:
                        h, w = page.shape[:2]
                        candidates.append((w * h, page))
                    except Exception:
                        pass
                    subifds = getattr(page, "pages", None)
                    if subifds:
                        collect_pages(subifds)

            collect_pages(tif.pages)
            if not candidates:
                return None
            candidates.sort(key=lambda item: item[0], reverse=True)

            orientation = 1
            try:
                root_tags = tif.pages[0].tags
                if "Orientation" in root_tags:
                    orientation = int(root_tags["Orientation"].value)
            except Exception:
                pass

            for _, page in candidates:
                try:
                    arr = page.asarray()
                    if arr.ndim == 3 and arr.shape[2] >= 3:
                        im = _normalize_array_to_uint8_rgb(arr, apply_srgb_gamma=(arr.dtype != np.uint8))
                        return _apply_tiff_orientation(im, orientation)
                    if arr.ndim == 2 and page.photometric == 1:
                        im = _normalize_array_to_uint8_rgb(arr, apply_srgb_gamma=(arr.dtype != np.uint8))
                        return _apply_tiff_orientation(im, orientation)
                except Exception:
                    continue
    except Exception:
        return None
    return None


def load_image_any_format(path: Path, options: Optional[ConversionOptions] = None) -> Tuple[Image.Image, Optional[bytes], str]:
    """Decodifica cualquier formato de imagen, vector, PSD, HDR/EXR o RAW/DNG."""
    opts = options or ConversionOptions()
    suffix = path.suffix.lower()

    # 1. DNG y +26 formatos de cámara RAW
    if suffix in RAW_EXTENSIONS:
        with _RAW_SEMAPHORE:
            if opts.raw_mode == "turbo":
                preview = _extract_embedded_dng_preview(path, min_long_edge=1600)
                if preview is not None:
                    return preview, None, "DNG-Turbo"

            if rawpy is not None:
                try:
                    with rawpy.imread(str(path)) as raw:
                        use_half = opts.raw_mode == "turbo"
                        rgb = raw.postprocess(
                            use_camera_wb=True,
                            use_auto_wb=False,
                            no_auto_bright=not opts.raw_auto_bright,
                            output_bps=8,
                            output_color=rawpy.ColorSpace.sRGB,
                            half_size=use_half,
                        )
                        return Image.fromarray(rgb, mode="RGB"), None, "LibRaw"
                except Exception:
                    pass

            tiff_im = _decode_dng_with_tifffile(path)
            if tiff_im is not None:
                return tiff_im, None, "DNG-TiffCodecs"

            any_preview = _extract_embedded_dng_preview(path, min_long_edge=1)
            if any_preview is not None:
                return any_preview, None, "DNG-Preview"

    # 2. Vector SVG / SVGZ (Rust resvg)
    if suffix in (".svg", ".svgz"):
        return read_svg(path), None, "Resvg-Rust"

    # 3. Adobe Photoshop PSD / PSB
    if suffix in (".psd", ".psb"):
        try:
            return read_psd(path), None, "PSD-Tools"
        except Exception:
            pass

    # 4. OpenEXR (.exr)
    if suffix == ".exr":
        return read_exr(path), None, "OpenEXR"

    # 5. Radiance HDR (.hdr / .rgbe / .pic)
    if suffix in (".hdr", ".rgbe"):
        return read_hdr(path), None, "Radiance-HDR"

    # 6. JPEG XL (.jxl)
    if suffix == ".jxl":
        return read_jxl(path), None, "JPEG-XL"

    # 7. Wireless Bitmap (.wbmp) y Windows Cursor (.cur)
    if suffix == ".wbmp":
        return read_wbmp(path), None, "WBMP"
    if suffix == ".cur":
        return read_cur(path), None, "CUR"

    # 8. Documentos PDF / EPS / PS / XPS
    if suffix in (".pdf", ".eps", ".ps", ".xps"):
        try:
            return read_document_page(path, dpi=220), None, "PyMuPDF"
        except Exception:
            pass

    # 9. Ruta universal Pillow (WEBP, PNG, JPG, AVIF, HEIC, GIF, BMP, TIFF, ICO, CUR, DDS, TGA, JP2, QOI, PCX, PPM, XBM, XPM, SGI, RAS...)
    with Image.open(path) as src:
        src.load()
        exif_bytes = src.info.get("exif") if opts.keep_exif else None
        im = ImageOps.exif_transpose(src)
        if im is src:
            im = src.copy()
        # Si es una imagen float32 (ej. PFM), normalizar a RGB/RGBA para conversión limpia
        if im.mode in ("F", "I", "I;16", "I;16L", "I;16B"):
            arr = np.asarray(im)
            im = _normalize_array_to_uint8_rgb(arr)
        return im, exif_bytes, "Pillow"


# --------------------------------------------------------------------------
# Escritura Universal (38 formatos de salida)
# --------------------------------------------------------------------------
def _apply_resize(im: Image.Image, preset: str) -> Image.Image:
    if not preset or preset == "original":
        return im
    w, h = im.size
    if preset == "50pct":
        return im.resize((max(1, w // 2), max(1, h // 2)), Image.Resampling.LANCZOS)
    try:
        max_edge = int(preset)
    except ValueError:
        return im
    longest = max(w, h)
    if longest <= max_edge:
        return im
    scale = max_edge / float(longest)
    return im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.LANCZOS)


def _flatten_alpha(im: Image.Image, bg_color: Tuple[int, int, int]) -> Image.Image:
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        background = Image.new("RGB", rgba.size, bg_color)
        background.paste(rgba, mask=rgba.split()[3])
        return background
    if im.mode != "RGB":
        return im.convert("RGB")
    return im


def _prepare_square_icon(im: Image.Image, max_side: int = 256) -> Image.Image:
    rgba = im.convert("RGBA")
    w, h = rgba.size
    side = max(w, h)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(rgba, ((side - w) // 2, (side - h) // 2), rgba)
    if side > max_side:
        canvas = canvas.resize((max_side, max_side), Image.Resampling.LANCZOS)
    return canvas


def save_image_to_format(
    im: Image.Image,
    output_path: Path,
    options: ConversionOptions,
    exif_bytes: Optional[bytes] = None,
) -> Tuple[int, int]:
    fmt_key = options.target_format.upper()
    if fmt_key not in OUTPUT_FORMATS:
        raise ValueError(f"Formato destino no soportado: {fmt_key}")

    fmt_meta = OUTPUT_FORMATS[fmt_key]
    pil_fmt = fmt_meta["pil"]
    q = max(10, min(100, int(options.quality)))

    im = _apply_resize(im, options.resize_preset)

    # Escritores especializados (@...)
    if pil_fmt == "@SVG":
        write_svg(im, output_path, mode=options.svg_mode)
        return im.size
    if pil_fmt == "@PSD":
        write_psd(im, output_path)
        return im.size
    if pil_fmt == "@EXR":
        write_exr(im, output_path)
        return im.size
    if pil_fmt == "@HDR":
        write_hdr(im, output_path)
        return im.size
    if pil_fmt == "@JXL":
        write_jxl(im, output_path, quality=q, lossless=options.lossless)
        return im.size
    if pil_fmt == "@CUR":
        write_cur(im, output_path)
        return (min(256, max(im.size)), min(256, max(im.size)))
    if pil_fmt == "@WBMP":
        write_wbmp(_flatten_alpha(im, options.bg_color), output_path)
        return im.size
    if pil_fmt == "@XPM":
        write_xpm(_flatten_alpha(im, options.bg_color), output_path)
        return im.size
    if pil_fmt == "@RAS":
        write_ras(_flatten_alpha(im, options.bg_color), output_path)
        return im.size
    if pil_fmt == "@DNG":
        write_linear_dng(_flatten_alpha(im, options.bg_color), output_path)
        return im.size
    if pil_fmt == "@PFM":
        write_pfm(_flatten_alpha(im, options.bg_color), output_path)
        return im.size

    # Ajustes especiales de modo de píxel para formatos específicos de Pillow
    if fmt_key in ("PBM", "XBM", "MSP"):
        im = _flatten_alpha(im, options.bg_color).convert("1")
    elif fmt_key == "PGM":
        im = _flatten_alpha(im, options.bg_color).convert("L")
    elif fmt_key == "PFM":
        im = _flatten_alpha(im, options.bg_color).convert("F")
    elif fmt_key == "ICO":
        im = _prepare_square_icon(im, max_side=256)
    elif fmt_key == "ICNS":
        im = _prepare_square_icon(im, max_side=512).resize((512, 512), Image.Resampling.LANCZOS)
    elif fmt_key == "BLP":
        # BLP1/BLP2 requiere potencias de 2 o paleta RGBA
        im = im.convert("P", palette=Image.Palette.ADAPTIVE)
    elif not fmt_meta["alpha"]:
        im = _flatten_alpha(im, options.bg_color)
    elif im.mode not in ("RGB", "RGBA"):
        has_a = "A" in im.getbands() or "transparency" in im.info
        im = im.convert("RGBA" if has_a else "RGB")

    save_kwargs = {}
    if exif_bytes and fmt_key in ("JPG", "WEBP", "TIFF", "PNG"):
        save_kwargs["exif"] = exif_bytes

    if fmt_key == "JPG":
        save_kwargs["quality"] = q
        save_kwargs["optimize"] = True
        if q >= 92:
            save_kwargs["subsampling"] = 0
    elif fmt_key == "WEBP":
        if options.lossless:
            save_kwargs["lossless"] = True
            save_kwargs["quality"] = 85
        else:
            save_kwargs["quality"] = q
            save_kwargs["method"] = 4
    elif fmt_key in ("AVIF", "HEIC"):
        save_kwargs["quality"] = q
    elif fmt_key in ("PNG", "APNG"):
        save_kwargs["compress_level"] = 6
    elif fmt_key == "TIFF":
        save_kwargs["compression"] = "tiff_adobe_deflate"
    elif fmt_key == "ICO":
        max_s = im.size[0]
        sizes = [s for s in (16, 24, 32, 48, 64, 128, 256) if s <= max_s] or [max_s]
        save_kwargs["sizes"] = [(s, s) for s in sizes]
    elif fmt_key == "PDF":
        save_kwargs["resolution"] = 300.0

    im.save(output_path, format=pil_fmt, **save_kwargs)
    return im.size


def make_thumbnail_data_url(path: Path, size: int = 96) -> str:
    """Genera una miniatura JPEG ligera en base64 para mostrar en la fila Liquid Glass."""
    import base64

    try:
        fast_opts = ConversionOptions(raw_mode="turbo")
        im, _, _ = load_image_any_format(path, fast_opts)
        try:
            im.thumbnail((size, size), Image.Resampling.BILINEAR)
            rgb = _flatten_alpha(im, (20, 28, 48))
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=78)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
        finally:
            im.close()
    except Exception:
        return ""


def convert_single_file(source_path: Path, options: ConversionOptions) -> ConversionResult:
    t0 = time.perf_counter()
    try:
        src_bytes = source_path.stat().st_size
    except OSError:
        src_bytes = 0

    try:
        fmt_key = options.target_format.upper()
        ext = OUTPUT_FORMATS[fmt_key]["ext"]
        out_path = _resolve_output_path(source_path, ext, options.output_dir, options.overwrite)

        im, exif_bytes, decoder = load_image_any_format(source_path, options)
        try:
            w, h = save_image_to_format(im, out_path, options, exif_bytes=exif_bytes)
        finally:
            im.close()

        out_bytes = out_path.stat().st_size
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return ConversionResult(
            source_path=source_path,
            output_path=out_path,
            success=True,
            elapsed_ms=elapsed_ms,
            source_bytes=src_bytes,
            output_bytes=out_bytes,
            dimensions=f"{w}×{h}",
            used_decoder=decoder,
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return ConversionResult(
            source_path=source_path,
            output_path=None,
            success=False,
            elapsed_ms=elapsed_ms,
            source_bytes=src_bytes,
            error=str(exc),
        )


def convert_batch(
    files: Sequence[Path],
    options: ConversionOptions,
    on_item_done: Optional[Callable[[ConversionResult, int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> List[ConversionResult]:
    total = len(files)
    if total == 0:
        return []

    if options.target_format.upper() == "PDF" and options.merge_pdf and total > 1:
        t0 = time.perf_counter()
        first = files[0]
        out_path = _resolve_output_path(
            first.with_name(f"{first.stem}_lote_{total}"),
            ".pdf",
            options.output_dir,
            options.overwrite,
        )
        rendered_pages: List[Image.Image] = []
        total_src_bytes = 0
        try:
            for f in files:
                if cancel_event and cancel_event.is_set():
                    break
                try:
                    total_src_bytes += f.stat().st_size
                except OSError:
                    pass
                im, _, _ = load_image_any_format(f, options)
                im = _apply_resize(im, options.resize_preset)
                im = _flatten_alpha(im, options.bg_color)
                rendered_pages.append(im)

            if not rendered_pages:
                return []

            head, tail = rendered_pages[0], rendered_pages[1:]
            head.save(out_path, format="PDF", resolution=300.0, save_all=True, append_images=tail)
            out_bytes = out_path.stat().st_size
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            res = ConversionResult(
                source_path=first,
                output_path=out_path,
                success=True,
                elapsed_ms=elapsed_ms,
                source_bytes=total_src_bytes,
                output_bytes=out_bytes,
                dimensions=f"{len(rendered_pages)} págs.",
                used_decoder="PDF-Merge",
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            res = ConversionResult(
                source_path=first,
                output_path=None,
                success=False,
                elapsed_ms=elapsed_ms,
                source_bytes=total_src_bytes,
                error=str(exc),
            )
        finally:
            for p_im in rendered_pages:
                p_im.close()

        if on_item_done:
            on_item_done(res, 1, 1)
        return [res]

    max_workers = min(8, max(2, os.cpu_count() or 4))
    results: List[ConversionResult] = []
    completed_count = 0

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {pool.submit(convert_single_file, f, options): f for f in files}
        for fut in as_completed(future_map):
            if cancel_event and cancel_event.is_set():
                break
            res = fut.result()
            results.append(res)
            completed_count += 1
            if on_item_done:
                on_item_done(res, completed_count, total)

    return results


def run_cli(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="FlashImg Liquid - Conversor universal de imágenes")
    parser.add_argument("inputs", nargs="+", help="Archivos o carpetas de imágenes a convertir")
    parser.add_argument("-f", "--format", default="PNG", choices=list(OUTPUT_FORMATS.keys()), type=str.upper)
    parser.add_argument("-q", "--quality", type=int, default=92)
    parser.add_argument("--raw-mode", choices=["quality", "turbo"], default="quality")
    parser.add_argument("-o", "--output-dir", type=str, default=None)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    files = collect_image_files(args.inputs)
    if not files:
        if not args.quiet:
            print("No se encontraron imágenes compatibles.")
        return 1

    opts = ConversionOptions(
        target_format=args.format,
        quality=args.quality,
        raw_mode=args.raw_mode,
        output_dir=Path(args.output_dir) if args.output_dir else None,
    )
    results = convert_batch(files, opts)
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
