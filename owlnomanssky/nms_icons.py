"""Supersampled anti-aliased vector glyph renderer for OwlNoManSky (pure Pillow)."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any

from PIL import Image, ImageDraw

ICON_NAMES: tuple[str, ...] = (
    "atlas",
    "deck",
    "mods",
    "hooks",
    "qol",
    "build",
    "sliders",
    "nexus",
    "saves",
    "shield",
    "rocket",
    "gallery",
    "tools",
    "settings",
    "check",
    "spark",
)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = (hex_color or "#F43F5E").lstrip("#")
    if len(cleaned) != 6:
        return (244, 63, 94)
    try:
        return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
    except ValueError:
        return (244, 63, 94)


@lru_cache(maxsize=256)
def render_nms_icon(name: str, size: int = 24, color: str = "#F43F5E") -> Image.Image:
    """Render a 4x supersampled anti-aliased transparent RGBA glyph."""
    key = (name or "atlas").strip().lower()
    s = max(64, int(size) * 4)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    hole = (0, 0, 0, 0)
    col = (*_rgb(color), 255)
    cx = cy = s // 2
    u = s * 0.42
    lw = max(4, s // 11)

    if key == "atlas":
        d.polygon([(cx, cy - u), (cx + u * 0.72, cy), (cx, cy + u), (cx - u * 0.72, cy)], fill=col)
        r = u * 0.28
        d.ellipse([cx - r, cy - u * 0.08 - r, cx + r, cy - u * 0.08 + r], fill=hole)
        r2 = u * 0.14
        d.ellipse([cx - r2, cy - u * 0.08 - r2, cx + r2, cy - u * 0.08 + r2], fill=col)
    elif key == "deck":
        gap = u * 0.14
        cell = u * 0.78
        for dx in (-1, 1):
            for dy in (-1, 1):
                x0 = cx + (gap if dx > 0 else -cell - gap * 0.4)
                y0 = cy + (gap if dy > 0 else -cell - gap * 0.4)
                x1 = x0 + cell
                y1 = y0 + cell
                d.rounded_rectangle([x0, y0, x1, y1], radius=int(s * 0.05), fill=col)
    elif key == "mods":
        d.polygon([(cx, cy - u), (cx + u * 0.92, cy - u * 0.45), (cx, cy + u * 0.08), (cx - u * 0.92, cy - u * 0.45)], fill=col)
        d.polygon([(cx - u * 0.92, cy - u * 0.24), (cx - u * 0.08, cy + u * 0.26), (cx - u * 0.08, cy + u), (cx - u * 0.92, cy + u * 0.48)], fill=col)
        d.polygon([(cx + u * 0.92, cy - u * 0.24), (cx + u * 0.08, cy + u * 0.26), (cx + u * 0.08, cy + u), (cx + u * 0.92, cy + u * 0.48)], fill=col)
    elif key == "hooks":
        d.line([(cx - u * 0.85, cy - u * 0.55), (cx, cy)], fill=col, width=lw)
        d.line([(cx - u * 0.85, cy + u * 0.55), (cx, cy)], fill=col, width=lw)
        d.line([(cx, cy), (cx + u * 0.82, cy)], fill=col, width=lw)
        for px, py, rad in (
            (cx - u * 0.82, cy - u * 0.55, u * 0.22),
            (cx - u * 0.82, cy + u * 0.55, u * 0.22),
            (cx + u * 0.80, cy, u * 0.24),
            (cx, cy, u * 0.30),
        ):
            d.ellipse([px - rad, py - rad, px + rad, py + rad], fill=col)
        hr = u * 0.13
        d.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=hole)
    elif key == "qol":
        d.rounded_rectangle([cx - u * 0.92, cy - u * 0.92, cx + u * 0.92, cy + u * 0.92], radius=int(s * 0.12), outline=col, width=lw)
        d.line([(cx - u * 0.42, cy - u * 0.42), (cx + u * 0.42, cy + u * 0.42)], fill=col, width=int(lw * 1.15))
        d.line([(cx + u * 0.42, cy - u * 0.42), (cx - u * 0.42, cy + u * 0.42)], fill=col, width=int(lw * 1.15))
    elif key == "build":
        d.chord([cx - u * 0.92, cy - u * 0.78, cx + u * 0.92, cy + u * 1.06], start=180, end=360, fill=col)
        d.rounded_rectangle([cx - u, cy + u * 0.28, cx + u, cy + u * 0.72], radius=int(s * 0.04), fill=col)
        d.rounded_rectangle([cx - u * 0.26, cy - u * 0.12, cx + u * 0.26, cy + u * 0.46], radius=int(s * 0.04), fill=hole)
    elif key == "sliders":
        for row_i, knob_x in ((-0.56, -0.34), (0.0, 0.34), (0.56, -0.10)):
            ry = cy + u * row_i
            d.rounded_rectangle([cx - u * 0.95, ry - lw * 0.42, cx + u * 0.95, ry + lw * 0.42], radius=lw, fill=col)
            kx = cx + u * knob_x
            kr = lw * 1.2
            d.ellipse([kx - kr, ry - kr, kx + kr, ry + kr], fill=hole, outline=col, width=max(3, lw // 2))
    elif key == "nexus":
        pr = u * 0.46
        d.ellipse([cx - pr, cy - pr, cx + pr, cy + pr], fill=col)
        d.arc([cx - u * 1.02, cy - u * 0.34, cx + u * 1.02, cy + u * 0.34], start=350, end=190, fill=col, width=lw)
        d.arc([cx - u * 1.02, cy - u * 0.34, cx + u * 1.02, cy + u * 0.34], start=205, end=335, fill=col, width=max(3, lw // 2))
    elif key == "saves":
        d.polygon([(cx, cy - u * 0.96), (cx + u * 0.34, cy - u * 0.18), (cx - u * 0.34, cy - u * 0.18)], fill=col)
        d.rounded_rectangle([cx - u * 0.22, cy - u * 0.12, cx + u * 0.22, cy + u * 0.62], radius=int(s * 0.03), fill=col)
        d.rounded_rectangle([cx - u * 0.85, cy + u * 0.56, cx + u * 0.85, cy + u * 0.92], radius=int(s * 0.05), fill=col)
    elif key == "shield":
        d.polygon(
            [
                (cx, cy - u * 0.98),
                (cx + u * 0.85, cy - u * 0.62),
                (cx + u * 0.72, cy + u * 0.22),
                (cx, cy + u * 1.02),
                (cx - u * 0.72, cy + u * 0.22),
                (cx - u * 0.85, cy - u * 0.62),
            ],
            fill=col,
        )
        d.line([(cx - u * 0.30, cy + u * 0.04), (cx - u * 0.06, cy + u * 0.30), (cx + u * 0.36, cy - u * 0.22)], fill=hole, width=int(lw * 1.15))
    elif key == "rocket":
        d.polygon(
            [
                (cx, cy - u * 1.04),
                (cx + u * 0.50, cy - u * 0.14),
                (cx + u * 0.40, cy + u * 0.62),
                (cx - u * 0.40, cy + u * 0.62),
                (cx - u * 0.50, cy - u * 0.14),
            ],
            fill=col,
        )
        d.polygon([(cx - u * 0.44, cy + u * 0.18), (cx - u * 0.92, cy + u * 0.84), (cx - u * 0.32, cy + u * 0.62)], fill=col)
        d.polygon([(cx + u * 0.44, cy + u * 0.18), (cx + u * 0.92, cy + u * 0.84), (cx + u * 0.32, cy + u * 0.62)], fill=col)
        d.ellipse([cx - u * 0.18, cy - u * 0.24, cx + u * 0.18, cy + u * 0.12], fill=hole)
    elif key == "gallery":
        d.rounded_rectangle([cx - u * 0.96, cy - u * 0.72, cx + u * 0.96, cy + u * 0.72], radius=int(s * 0.08), outline=col, width=lw)
        d.polygon([(cx - u * 0.72, cy + u * 0.48), (cx - u * 0.18, cy - u * 0.12), (cx + u * 0.20, cy + u * 0.26), (cx + u * 0.46, cy + u * 0.02), (cx + u * 0.76, cy + u * 0.48)], fill=col)
        d.ellipse([cx + u * 0.22, cy - u * 0.46, cx + u * 0.56, cy - u * 0.12], fill=col)
    elif key == "tools":
        d.line([(cx - u * 0.72, cy + u * 0.72), (cx + u * 0.44, cy - u * 0.44)], fill=col, width=int(lw * 1.45))
        d.ellipse([cx + u * 0.12, cy - u * 0.88, cx + u * 0.92, cy - u * 0.08], fill=col)
        d.polygon([(cx + u * 0.48, cy - u * 0.48), (cx + u * 1.02, cy - u * 0.96), (cx + u * 0.96, cy - u * 0.36)], fill=hole)
        d.ellipse([cx - u * 0.88, cy + u * 0.50, cx - u * 0.48, cy + u * 0.90], fill=col)
    elif key == "settings":
        r_out = u * 0.94
        r_in = u * 0.66
        pts = []
        for i in range(16):
            ang = math.radians(i * 22.5)
            r = r_out if i % 2 == 0 else r_in
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        d.polygon(pts, fill=col)
        hr = u * 0.34
        d.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=hole)
    elif key == "check":
        d.line([(cx - u * 0.78, cy + u * 0.06), (cx - u * 0.20, cy + u * 0.66), (cx + u * 0.84, cy - u * 0.56)], fill=col, width=int(lw * 1.45), joint="curve")
    elif key == "spark":
        r_out = u * 0.98
        r_in = u * 0.38
        pts = []
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            r = r_out if i % 2 == 0 else r_in
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        d.polygon(pts, fill=col)
    else:
        d.ellipse([cx - u * 0.68, cy - u * 0.68, cx + u * 0.68, cy + u * 0.68], fill=col)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def qt_icon(name: str, size: int = 20, color: str = "#F43F5E") -> Any:
    """Convert a rendered RGBA glyph into a Qt QIcon."""
    from PyQt6.QtGui import QIcon, QImage, QPixmap

    pil_img = render_nms_icon(name, size=size * 2, color=color)
    data = pil_img.tobytes("raw", "RGBA")
    qimg = QImage(data, pil_img.width, pil_img.height, QImage.Format.Format_RGBA8888).copy()
    return QIcon(QPixmap.fromImage(qimg))
