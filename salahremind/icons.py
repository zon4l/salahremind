from __future__ import annotations

import sys
from pathlib import Path


def asset_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / "assets"
    return Path(__file__).resolve().parent.parent / "assets"


def _crescent(size: int):
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    pad = max(1, size // 16)
    draw.ellipse((pad, pad, size - pad - 1, size - pad - 1), fill=(126, 174, 156, 255))

    mask = Image.new("L", (size, size), 0)
    mask_draw = ImageDraw.Draw(mask)
    inset = size * 0.27
    mask_draw.ellipse((inset, inset * 0.85, size - inset * 0.72, size - inset * 0.78), fill=255)
    mask_draw.ellipse(
        (inset * 1.45, inset * 0.62, size - inset * 0.28, size - inset * 0.95),
        fill=0,
    )
    moon = Image.new("RGBA", (size, size), (240, 235, 227, 255))
    image.paste(moon, (0, 0), mask)
    return image


def ensure_icons() -> tuple[Path, Path]:
    assets = asset_dir()
    png = assets / "icon.png"
    ico = assets / "icon.ico"
    if png.exists() and ico.exists():
        return png, ico
    from PIL import Image

    assets.mkdir(parents=True, exist_ok=True)
    master = _crescent(256)
    master.save(png)
    master.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
    return png, ico
