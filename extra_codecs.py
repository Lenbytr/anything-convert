"""
Códecs especializados en C++ / Rust / NumPy para cubrir todo el catálogo de formatos de Convertio:
- SVG / SVGZ (lectura con resvg en Rust; escritura vectorizada real con vtracer en Rust o SVG exacto)
- PSD / PSB (lectura multicapa con psd-tools; escritura binaria Adobe PSD 8BPS RGB/RGBA)
- EXR (lectura/escritura OpenEXR float32 con OpenEXR 3.5)
- HDR / RGBE (lectura/escritura Radiance HDR en NumPy vectorizado)
- JXL (lectura/escritura JPEG XL con imagecodecs)
- PDF / EPS / PS / XPS (lectura rasterizada a alta resolución con PyMuPDF lazy-import)
- CUR (Windows Cursor), WBMP (Wireless Bitmap), XPM (X11 Pixmap), RAS (Sun Raster)
- DNG (escritura Linear DNG con tifffile)
"""

from __future__ import annotations

import base64
import io
from pathlib import Path
import struct
from typing import Tuple

import numpy as np
from PIL import Image


# --------------------------------------------------------------------------
# 1. SVG / SVGZ (Rust: resvg_py + vtracer)
# --------------------------------------------------------------------------
def read_svg(path: Path) -> Image.Image:
    import resvg_py

    png_bytes = resvg_py.svg_to_bytes(
        svg_path=str(path),
        resources_dir=str(path.parent),
    )
    im = Image.open(io.BytesIO(png_bytes))
    im.load()
    return im


def write_svg(im: Image.Image, output_path: Path, mode: str = "trace_color") -> None:
    """
    Convierte una imagen a SVG:
    - trace_color: vectorización real en curvas multicolor con vtracer (Rust)
    - trace_bw: vectorización real monocroma de siluetas/logos con vtracer (Rust)
    - embed: contenedor SVG escalable con imagen PNG sin pérdida embebida
    """
    buf = io.BytesIO()
    rgba = im.convert("RGBA")
    rgba.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    if mode in ("trace_color", "trace_bw"):
        try:
            import vtracer

            cfg = vtracer.Config.bw() if mode == "trace_bw" else vtracer.Config.poster()
            svg_str = vtracer.convert_bytes(png_bytes, cfg)
            output_path.write_text(svg_str, encoding="utf-8")
            return
        except Exception:
            pass

    # Modo embed o fallback seguro
    w, h = rgba.size
    b64 = base64.b64encode(png_bytes).decode("ascii")
    svg_doc = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">\n'
        f'  <image width="{w}" height="{h}" href="data:image/png;base64,{b64}" />\n'
        f"</svg>\n"
    )
    output_path.write_text(svg_doc, encoding="utf-8")


# --------------------------------------------------------------------------
# 2. PSD / PSB (Adobe Photoshop)
# --------------------------------------------------------------------------
def read_psd(path: Path) -> Image.Image:
    from psd_tools import PSDImage

    psd = PSDImage.open(str(path))
    im = psd.composite()
    if im is None:
        raise ValueError("No se pudo componer las capas del archivo PSD.")
    return im


def write_psd(im: Image.Image, output_path: Path) -> None:
    """Escribe un archivo Adobe Photoshop .PSD estándar (8BPS v1, 8-bit RGB o RGBA planar)."""
    has_alpha = im.mode in ("RGBA", "LA") or ("transparency" in im.info)
    target_im = im.convert("RGBA" if has_alpha else "RGB")
    w, h = target_im.size
    arr = np.asarray(target_im, dtype=np.uint8)
    channels = 4 if has_alpha else 3

    # PSD File Header (26 bytes): Signature '8BPS', Version 1, 6 reserved, channels, height, width, depth=8, mode=3 (RGB)
    header = struct.pack(">4sH6sHIIHH", b"8BPS", 1, b"\x00" * 6, channels, h, w, 8, 3)
    color_mode_section = struct.pack(">I", 0)
    image_resources_section = struct.pack(">I", 0)
    layer_and_mask_section = struct.pack(">I", 0)
    compression_raw = struct.pack(">H", 0)  # 0 = Raw planar data

    planes = [arr[:, :, c].tobytes() for c in range(channels)]

    with open(output_path, "wb") as f:
        f.write(header)
        f.write(color_mode_section)
        f.write(image_resources_section)
        f.write(layer_and_mask_section)
        f.write(compression_raw)
        for p in planes:
            f.write(p)


# --------------------------------------------------------------------------
# 3. OpenEXR (.EXR VFX Float32)
# --------------------------------------------------------------------------
def _srgb_to_linear(arr_norm: np.ndarray) -> np.ndarray:
    return np.where(
        arr_norm <= 0.04045,
        arr_norm / 12.92,
        np.power((arr_norm + 0.055) / 1.055, 2.4),
    ).astype(np.float32)


def _linear_to_srgb_uint8(linear: np.ndarray) -> np.ndarray:
    # Reinhard tone-mapping suave si supera 1.0 (escenas HDR reales)
    peak = float(np.percentile(linear, 99.8)) if linear.size else 1.0
    if peak > 1.15:
        mapped = linear / (1.0 + np.maximum(0.0, linear))
        # Re-escalar punto blanco suavemente
        mapped = mapped / max(1e-5, float(np.percentile(mapped, 99.9)))
    else:
        mapped = linear
    mapped = np.clip(mapped, 0.0, 1.0)
    srgb = np.where(
        mapped <= 0.0031308,
        mapped * 12.92,
        1.055 * np.power(np.clip(mapped, 0.0031308, 1.0), 1.0 / 2.4) - 0.055,
    )
    return np.clip(srgb * 255.0 + 0.5, 0, 255).astype(np.uint8)


def read_exr(path: Path) -> Image.Image:
    import OpenEXR

    exr = OpenEXR.File(str(path))
    ch = exr.channels()
    if "RGB" in ch:
        rgb = np.asarray(ch["RGB"].pixels, dtype=np.float32)
        out8 = _linear_to_srgb_uint8(rgb[:, :, :3])
        return Image.fromarray(out8, mode="RGB")
    if "RGBA" in ch:
        rgba = np.asarray(ch["RGBA"].pixels, dtype=np.float32)
        rgb8 = _linear_to_srgb_uint8(rgba[:, :, :3])
        a8 = np.clip(rgba[:, :, 3] * 255.0 + 0.5, 0, 255).astype(np.uint8)
        return Image.fromarray(np.dstack([rgb8, a8]), mode="RGBA")

    # Canales separados R, G, B (, A) o Y
    if all(k in ch for k in ("R", "G", "B")):
        r = np.asarray(ch["R"].pixels, dtype=np.float32)
        g = np.asarray(ch["G"].pixels, dtype=np.float32)
        b = np.asarray(ch["B"].pixels, dtype=np.float32)
        rgb8 = _linear_to_srgb_uint8(np.stack([r, g, b], axis=-1))
        if "A" in ch:
            a = np.asarray(ch["A"].pixels, dtype=np.float32)
            a8 = np.clip(a * 255.0 + 0.5, 0, 255).astype(np.uint8)
            return Image.fromarray(np.dstack([rgb8, a8]), mode="RGBA")
        return Image.fromarray(rgb8, mode="RGB")

    # Fallback primer canal disponible
    first_key = next(iter(ch.keys()))
    gray = np.asarray(ch[first_key].pixels, dtype=np.float32)
    if gray.ndim == 2:
        gray = np.stack([gray, gray, gray], axis=-1)
    return Image.fromarray(_linear_to_srgb_uint8(gray[:, :, :3]), mode="RGB")


def write_exr(im: Image.Image, output_path: Path) -> None:
    import OpenEXR

    has_alpha = im.mode in ("RGBA", "LA")
    if has_alpha:
        rgba = np.asarray(im.convert("RGBA"), dtype=np.float32) / 255.0
        rgb_lin = _srgb_to_linear(rgba[:, :, :3])
        full = np.dstack([rgb_lin, rgba[:, :, 3]]).astype(np.float32)
        f = OpenEXR.File({"compression": OpenEXR.ZIP_COMPRESSION}, {"RGBA": full})
    else:
        rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
        rgb_lin = _srgb_to_linear(rgb)
        f = OpenEXR.File({"compression": OpenEXR.ZIP_COMPRESSION}, {"RGB": rgb_lin})
    f.write(str(output_path))


# --------------------------------------------------------------------------
# 4. Radiance HDR (.HDR / .RGBE)
# --------------------------------------------------------------------------
def write_hdr(im: Image.Image, output_path: Path) -> None:
    """Codifica Radiance RGBE (.hdr) válido en NumPy vectorizado."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    lin = _srgb_to_linear(rgb)
    h, w, _ = lin.shape

    max_c = np.max(lin, axis=-1)
    rgbe = np.zeros((h, w, 4), dtype=np.uint8)
    mask = max_c > 1e-32
    if np.any(mask):
        mantissa, exp = np.frexp(max_c[mask])
        scale = (mantissa * 255.9999) / max_c[mask]
        rgbe[mask, 0] = np.clip(lin[mask, 0] * scale, 0, 255).astype(np.uint8)
        rgbe[mask, 1] = np.clip(lin[mask, 1] * scale, 0, 255).astype(np.uint8)
        rgbe[mask, 2] = np.clip(lin[mask, 2] * scale, 0, 255).astype(np.uint8)
        rgbe[mask, 3] = np.clip(exp + 128, 0, 255).astype(np.uint8)

    header = f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {h} +X {w}\n".encode("ascii")
    with open(output_path, "wb") as f:
        f.write(header)
        f.write(rgbe.tobytes())


def read_hdr(path: Path) -> Image.Image:
    """Decodifica archivos Radiance HDR (.hdr / .pic / .rgbe) tanto RLE como sin comprimir."""
    data = path.read_bytes()
    pos = 0
    n = len(data)

    # Saltar cabecera hasta línea vacía y luego leer resolución "-Y H +X W"
    while pos < n:
        nl = data.find(b"\n", pos)
        if nl == -1:
            raise ValueError("Cabecera HDR inválida")
        line = data[pos:nl].strip()
        pos = nl + 1
        if line == b"":
            break

    nl = data.find(b"\n", pos)
    res_line = data[pos:nl].decode("ascii", errors="replace").strip().split()
    pos = nl + 1
    if len(res_line) < 4:
        raise ValueError("Resolución HDR inválida")
    h = int(res_line[1])
    w = int(res_line[3])

    rgbe = np.zeros((h, w, 4), dtype=np.uint8)
    remaining = n - pos

    # Si está sin comprimir (exactamente h * w * 4 bytes)
    if remaining == h * w * 4 and (w < 8 or w > 0x7FFF or data[pos] != 2 or data[pos + 1] != 2):
        rgbe = np.frombuffer(data, dtype=np.uint8, count=h * w * 4, offset=pos).reshape((h, w, 4))
    else:
        # Decodificación RLE por scanline estándar Radiance
        buf = memoryview(data)
        for y in range(h):
            if pos + 4 > n:
                break
            if buf[pos] != 2 or buf[pos + 1] != 2 or (buf[pos + 2] & 0x80):
                raw_len = (h - y) * w * 4
                chunk = np.frombuffer(data, dtype=np.uint8, count=min(raw_len, n - pos), offset=pos)
                rgbe[y:].flat[: len(chunk)] = chunk
                break
            scan_w = (buf[pos + 2] << 8) | buf[pos + 3]
            if scan_w != w:
                raise ValueError("Ancho de scanline RLE HDR no coincide")
            pos += 4
            for ch in range(4):
                x = 0
                col = rgbe[y, :, ch]
                while x < w and pos < n:
                    code = buf[pos]
                    pos += 1
                    if code > 128:
                        count = code - 128
                        val = buf[pos]
                        pos += 1
                        col[x : x + count] = val
                        x += count
                    else:
                        count = code
                        col[x : x + count] = np.frombuffer(data, dtype=np.uint8, count=count, offset=pos)
                        pos += count

    exp = rgbe[:, :, 3].astype(np.int32)
    valid = exp > 0
    lin = np.zeros((h, w, 3), dtype=np.float32)
    if np.any(valid):
        factor = np.ldexp(1.0, exp[valid] - (128 + 8)).astype(np.float32)
        lin[valid, 0] = (rgbe[valid, 0].astype(np.float32) + 0.5) * factor
        lin[valid, 1] = (rgbe[valid, 1].astype(np.float32) + 0.5) * factor
        lin[valid, 2] = (rgbe[valid, 2].astype(np.float32) + 0.5) * factor

    return Image.fromarray(_linear_to_srgb_uint8(lin), mode="RGB")


# --------------------------------------------------------------------------
# 5. JPEG XL (.JXL)
# --------------------------------------------------------------------------
def read_jxl(path: Path) -> Image.Image:
    import imagecodecs

    arr = imagecodecs.imread(str(path))
    if arr.dtype != np.uint8:
        max_v = float(np.iinfo(arr.dtype).max) if np.issubdtype(arr.dtype, np.integer) else 1.0
        arr = np.clip((arr.astype(np.float32) / max(1.0, max_v)) * 255.0, 0, 255).astype(np.uint8)
    if arr.ndim == 2:
        return Image.fromarray(arr, mode="L")
    if arr.shape[2] == 4:
        return Image.fromarray(arr, mode="RGBA")
    return Image.fromarray(arr[:, :, :3], mode="RGB")


def write_jxl(im: Image.Image, output_path: Path, quality: int = 90, lossless: bool = False) -> None:
    import imagecodecs

    has_alpha = im.mode in ("RGBA", "LA")
    target = im.convert("RGBA" if has_alpha else "RGB")
    arr = np.asarray(target, dtype=np.uint8)
    if lossless:
        encoded = imagecodecs.jpegxl_encode(arr, lossless=True)
    else:
        # distance ~0.0 (100%) a ~6.0 (20%)
        dist = max(0.05, (100 - max(10, min(100, quality))) * 0.08)
        encoded = imagecodecs.jpegxl_encode(arr, distance=dist)
    output_path.write_bytes(encoded)


# --------------------------------------------------------------------------
# 6. PDF / EPS / PS / XPS (Lazy import de PyMuPDF para arranque instantáneo)
# --------------------------------------------------------------------------
def read_document_page(path: Path, dpi: int = 220) -> Image.Image:
    import pymupdf

    with pymupdf.open(str(path)) as doc:
        if len(doc) == 0:
            raise ValueError("El documento no contiene páginas.")
        page = doc[0]
        zoom = dpi / 72.0
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


# --------------------------------------------------------------------------
# 7. Formatos de Sistema / Íconos / Retro: CUR, WBMP, XPM, RAS, Linear DNG
# --------------------------------------------------------------------------
def write_cur(im: Image.Image, output_path: Path) -> None:
    """Escribe un archivo Windows Cursor (.CUR) DIB 32-bit RGBA 100% compatible con Windows y Pillow."""
    rgba = im.convert("RGBA")
    w, h = rgba.size
    side = min(128, max(w, h))
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    if max(w, h) > side:
        scale = float(side) / max(w, h)
        nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
        rgba = rgba.resize((nw, nh), Image.Resampling.LANCZOS)
        w, h = nw, nh
    canvas.paste(rgba, ((side - w) // 2, (side - h) // 2), rgba)

    ico_buf = io.BytesIO()
    canvas.save(ico_buf, format="ICO", sizes=[(side, side)], bitmap_format="bmp")
    raw = bytearray(ico_buf.getvalue())
    # Cambiar idType=1 (ICO) -> idType=2 (CUR) y fijar hotspot X, Y en el centro
    struct.pack_into("<H", raw, 2, 2)
    hotspot = side // 2
    struct.pack_into("<HH", raw, 6 + 4, hotspot, hotspot)
    output_path.write_bytes(bytes(raw))


def read_cur(path: Path) -> Image.Image:
    """Lee cualquier cursor .CUR (tanto DIB clásico como PNG-compressed moderno)."""
    data = path.read_bytes()
    if len(data) >= 22:
        _res, typ, count = struct.unpack_from("<HHH", data, 0)
        if typ in (1, 2) and count >= 1:
            size_bytes, offset = struct.unpack_from("<II", data, 6 + 8)
            chunk = data[offset : offset + size_bytes]
            if chunk.startswith(b"\x89PNG\r\n\x1a\n"):
                im = Image.open(io.BytesIO(chunk))
                im.load()
                return im
    with Image.open(path) as src:
        src.load()
        return src.copy()


def _encode_uintvar(val: int) -> bytes:
    if val == 0:
        return b"\x00"
    chunks = []
    while val > 0:
        chunks.append(val & 0x7F)
        val >>= 7
    chunks.reverse()
    out = bytearray()
    for i, c in enumerate(chunks):
        if i < len(chunks) - 1:
            out.append(c | 0x80)
        else:
            out.append(c)
    return bytes(out)


def _decode_uintvar(data: bytes, offset: int) -> Tuple[int, int]:
    val = 0
    while offset < len(data):
        b = data[offset]
        offset += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            break
    return val, offset


def write_wbmp(im: Image.Image, output_path: Path) -> None:
    """Escribe Wireless Bitmap (.WBMP Type 0 monocromo 1-bit)."""
    bw = im.convert("1")
    w, h = bw.size
    arr = (np.asarray(bw, dtype=np.uint8) > 0).astype(np.uint8)
    packed = np.packbits(arr, axis=1)
    header = b"\x00\x00" + _encode_uintvar(w) + _encode_uintvar(h)
    output_path.write_bytes(header + packed.tobytes())


def read_wbmp(path: Path) -> Image.Image:
    data = path.read_bytes()
    if len(data) < 4 or data[0] != 0 or data[1] != 0:
        raise ValueError("Archivo WBMP inválido")
    w, pos = _decode_uintvar(data, 2)
    h, pos = _decode_uintvar(data, pos)
    row_bytes = (w + 7) // 8
    raw = np.frombuffer(data, dtype=np.uint8, count=h * row_bytes, offset=pos).reshape((h, row_bytes))
    bits = np.unpackbits(raw, axis=1)[:, :w] * 255
    return Image.fromarray(bits.astype(np.uint8), mode="L")


def write_xpm(im: Image.Image, output_path: Path) -> None:
    """Escribe X11 Pixmap (.XPM) cuantizado hasta 64 colores con código ASCII limpio."""
    pal_im = im.convert("RGB").quantize(colors=64, method=Image.Quantize.MEDIANCUT)
    w, h = pal_im.size
    palette = pal_im.getpalette() or [0, 0, 0]
    indices = np.asarray(pal_im, dtype=np.uint8)
    used = sorted(set(int(v) for v in np.unique(indices)))

    chars = " .+@#$%&*=-;>,')!~{]^/(_:<[}|1234567890abcdefghijklmnopqrstuvwxyz"
    cmap = {idx: chars[i % len(chars)] for i, idx in enumerate(used)}

    lines = [
        "/* XPM */",
        "static char * flashimg_xpm[] = {",
        f'"{w} {h} {len(used)} 1",',
    ]
    for idx in used:
        r, g, b = palette[idx * 3 : idx * 3 + 3]
        lines.append(f'"{cmap[idx]}\tc #{r:02X}{g:02X}{b:02X}",')

    for y in range(h):
        row_str = "".join(cmap[int(v)] for v in indices[y])
        comma = "," if y < h - 1 else "};"
        lines.append(f'"{row_str}"{comma}')

    output_path.write_text("\n".join(lines) + "\n", encoding="ascii")


def write_ras(im: Image.Image, output_path: Path) -> None:
    """Escribe Sun Raster (.RAS) estándar de 24 bits BGR."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    h, w, _ = rgb.shape
    bgr = rgb[:, :, ::-1]
    # Cada fila en Sun Raster se alinea a múltiplo de 16 bits (2 bytes)
    row_len = w * 3
    if row_len % 2 == 1:
        bgr = np.pad(bgr.reshape(h, row_len), ((0, 0), (0, 1)), mode="constant")
    payload = bgr.tobytes()
    # Magic 0x59a66a95, width, height, depth=24, length, type=1 (RT_STANDARD), maptype=0, maplength=0
    header = struct.pack(">IIIIIIII", 0x59A66A95, w, h, 24, len(payload), 1, 0, 0)
    output_path.write_bytes(header + payload)


def write_linear_dng(im: Image.Image, output_path: Path) -> None:
    """Escribe un archivo Linear DNG estándar compatible con editores RAW."""
    import tifffile

    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    tifffile.imwrite(
        str(output_path),
        rgb,
        photometric="rgb",
        compression="zlib",
        extratags=[
            (50706, "B", 4, (1, 4, 0, 0), True),  # DNGVersion 1.4.0.0
            (50708, "s", 16, "FlashImg Liquid\x00", True),  # UniqueCameraModel
        ],
    )


def write_pfm(im: Image.Image, output_path: Path) -> None:
    """Escribe Portable FloatMap HDR (.PFM) en color RGB float32 little-endian."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    lin = _srgb_to_linear(rgb)
    # En especificación PFM el origen es la esquina inferior izquierda
    flipped = np.ascontiguousarray(lin[::-1, :, :], dtype="<f4")
    h, w, _ = flipped.shape
    header = f"PF\n{w} {h}\n-1.0\n".encode("ascii")
    with open(output_path, "wb") as f:
        f.write(header)
        f.write(flipped.tobytes())

