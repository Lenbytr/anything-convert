"""Ícono de Anything Convert: cápsula negra con una imagen, un video y un archivo apilados."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

WORK = 2048  # lienzo de trabajo (se reduce con supersampling)


def _squircle_mask(size: int, scale: float = 1.0, n: float = 5.0) -> Image.Image:
    ax = np.linspace(-1, 1, size, dtype=np.float32)
    x, y = np.meshgrid(ax, ax)
    r = (np.abs(x) ** n + np.abs(y) ** n) ** (1.0 / n)
    return Image.fromarray(((r <= scale) * 255).astype(np.uint8), "L")


def _gradient(size, c0, c1, angle_deg=135):
    w, h = size
    a = np.deg2rad(angle_deg)
    xs = np.linspace(-0.5, 0.5, w, dtype=np.float32)
    ys = np.linspace(-0.5, 0.5, h, dtype=np.float32)
    gx, gy = np.meshgrid(xs, ys)
    t = np.clip((gx * np.cos(a) + gy * np.sin(a)) + 0.5, 0, 1)[..., None]
    arr = np.array(c0, dtype=np.float32) * (1 - t) + np.array(c1, dtype=np.float32) * t
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def _rounded_mask(size, radius):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    return m


def _card(kind: str, w: int, h: int) -> Image.Image:
    palettes = {
        "image": ((88, 140, 255), (140, 96, 255)),
        "video": ((255, 140, 96), (255, 58, 120)),
        "file": ((52, 224, 170), (14, 150, 170)),
    }
    c0, c1 = palettes[kind]
    radius = int(w * 0.17)
    card = _gradient((w, h), c0, c1, 135).convert("RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    white = (255, 255, 255)

    if kind == "image":
        d.ellipse([w * 0.58, h * 0.17, w * 0.78, h * 0.17 + w * 0.20], fill=white + (240,))
        d.polygon([(w * 0.08, h * 0.86), (w * 0.38, h * 0.46), (w * 0.58, h * 0.70),
                   (w * 0.70, h * 0.56), (w * 0.94, h * 0.86)], fill=white + (235,))
        d.polygon([(w * 0.08, h * 0.86), (w * 0.38, h * 0.46), (w * 0.52, h * 0.64),
                   (w * 0.30, h * 0.86)], fill=white + (60,))
    elif kind == "video":
        cx, cy, r = w * 0.60, h * 0.42, w * 0.25
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=white + (58,))
        s = w * 0.15
        d.polygon([(cx - s * 0.65, cy - s * 1.05), (cx - s * 0.65, cy + s * 1.05), (cx + s * 1.1, cy)],
                  fill=white + (250,))
        for i in range(4):  # perforaciones de película
            y = h * (0.12 + i * 0.07)
            d.rounded_rectangle([w * 0.08, y, w * 0.14, y + h * 0.035], radius=6, fill=white + (150,))
            d.rounded_rectangle([w * 0.86, y, w * 0.92, y + h * 0.035], radius=6, fill=white + (150,))
    else:  # archivo / documento
        fold = w * 0.30
        d.polygon([(w - fold, 0), (w - fold, fold), (w, fold)], fill=(255, 255, 255, 120))
        d.rounded_rectangle([w * 0.14, h * 0.20, w * 0.48, h * 0.25], radius=14, fill=white + (245,))
        for i, frac in enumerate((0.78, 0.86, 0.62)):
            y = h * (0.34 + i * 0.105)
            d.rounded_rectangle([w * 0.16, y, w * (0.16 + 0.68 * frac), y + h * 0.045], radius=14,
                                fill=white + (190,))

    card = Image.alpha_composite(card, overlay)
    gloss = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).polygon([(0, 0), (w * 0.78, 0), (0, h * 0.62)], fill=(255, 255, 255, 46))
    card = Image.alpha_composite(card, gloss)

    mask = _rounded_mask((w, h), radius)
    if kind == "file":
        ImageDraw.Draw(mask).polygon([(w - w * 0.30, 0), (w, 0), (w, w * 0.30)], fill=0)
    rim = ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(7)))
    rim_layer = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    rim_layer.putalpha(rim.point(lambda v: int(v * 0.5)))
    card = Image.alpha_composite(card, rim_layer)
    card.putalpha(mask)
    return card


def _place(canvas: Image.Image, card: Image.Image, center, angle) -> None:
    rot = card.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    shadow = Image.new("RGBA", rot.size, (0, 0, 0, 0))
    shadow.putalpha(rot.split()[3].point(lambda v: int(v * 0.65)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(WORK * 0.016))
    x = int(center[0] - rot.width / 2)
    y = int(center[1] - rot.height / 2)
    canvas.alpha_composite(shadow, (x, y + int(WORK * 0.016)))
    canvas.alpha_composite(rot, (x, y))


def render_icon(size: int = 1024) -> Image.Image:
    S = WORK
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    mask = _squircle_mask(S, 1.0)
    bg = _gradient((S, S), (26, 27, 34), (4, 4, 6), 100).convert("RGBA")
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([S * 0.05, -S * 0.35, S * 0.95, S * 0.45], fill=(255, 255, 255, 26))
    bg = Image.alpha_composite(bg, glow.filter(ImageFilter.GaussianBlur(S * 0.06)))
    base.paste(bg, (0, 0), mask)

    # borde de cristal: más brillante arriba-izquierda
    rim = ImageChops.subtract(mask, _squircle_mask(S, 0.992))
    rim_grad = _gradient((S, S), (255, 255, 255), (70, 74, 90), 120).convert("RGBA")
    base.paste(rim_grad, (0, 0), rim.point(lambda v: int(v * 0.55)))

    cw, ch = int(S * 0.34), int(S * 0.43)
    cards = {k: _card(k, cw, ch) for k in ("file", "video", "image")}
    _place(base, cards["file"], (S * 0.31, S * 0.45), 12)
    _place(base, cards["video"], (S * 0.69, S * 0.45), -12)
    _place(base, cards["image"], (S * 0.50, S * 0.56), 0)

    return base.resize((size, size), Image.Resampling.LANCZOS)


def ensure_app_icon(assets_dir: Path, force: bool = False) -> Path:
    assets_dir.mkdir(parents=True, exist_ok=True)
    ico_path = assets_dir / "anything_convert.ico"
    png_path = assets_dir / "anything_convert.png"
    if ico_path.exists() and png_path.exists() and not force:
        return ico_path

    icon = render_icon(1024)
    icon.resize((512, 512), Image.Resampling.LANCZOS).save(png_path, format="PNG")
    icon.save(ico_path, format="ICO",
              sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico_path


if __name__ == "__main__":
    print(ensure_app_icon(Path(__file__).resolve().parent / "assets", force=True))
