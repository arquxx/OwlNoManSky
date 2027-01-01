"""Generate multi-size OwlNoManSky .ico & .png (No Man's Sky / Atlas-inspired cosmic owl emblem)."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
ICO_PATH = ASSETS_DIR / "owlnomanssky.ico"
PNG_PATH = ASSETS_DIR / "owlnomanssky.png"


def render_icon(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Rounded deep cosmic indigo badge
    pad = int(size * 0.04)
    radius = int(size * 0.22)
    d.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(11, 16, 30, 255),
        outline=(232, 74, 95, 255),
        width=max(2, size // 28),
    )

    # Atlas-inspired diamond halo
    cx = size // 2
    cy = int(size * 0.41)
    dr = int(size * 0.30)
    d.polygon(
        [(cx, cy - dr), (cx + int(dr * 0.78), cy), (cx, cy + dr), (cx - int(dr * 0.78), cy)],
        fill=(26, 34, 62, 255),
        outline=(240, 108, 92, 255),
        width=max(2, size // 52),
    )

    # Subtle glowing crimson Atlas core behind head
    cr = int(size * 0.13)
    d.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=(214, 58, 76, 145))

    # Stylized owl ear tufts + head silhouette
    head_y = int(size * 0.39)
    head_r = int(size * 0.19)
    d.polygon(
        [
            (cx - int(head_r * 0.90), head_y - int(head_r * 0.20)),
            (cx - int(head_r * 1.12), head_y - int(head_r * 1.12)),
            (cx - int(head_r * 0.28), head_y - int(head_r * 0.65)),
        ],
        fill=(238, 242, 255, 255),
    )
    d.polygon(
        [
            (cx + int(head_r * 0.90), head_y - int(head_r * 0.20)),
            (cx + int(head_r * 1.12), head_y - int(head_r * 1.12)),
            (cx + int(head_r * 0.28), head_y - int(head_r * 0.65)),
        ],
        fill=(238, 242, 255, 255),
    )
    d.ellipse(
        [cx - head_r, head_y - head_r, cx + head_r, head_y + head_r],
        fill=(238, 242, 255, 255),
    )

    # Star-explorer visor eyes (deep slate + glowing cyan/amber)
    eye_dx = int(head_r * 0.42)
    eye_y = head_y - int(head_r * 0.04)
    eye_r = max(3, int(head_r * 0.35))
    pupil_r = max(1, int(eye_r * 0.50))
    for sign in (-1, 1):
        ex = cx + sign * eye_dx
        d.ellipse([ex - eye_r, eye_y - eye_r, ex + eye_r, eye_y + eye_r], fill=(11, 16, 30, 255))
        d.ellipse([ex - pupil_r, eye_y - pupil_r, ex + pupil_r, eye_y + pupil_r], fill=(78, 224, 248, 255))

    # Beak (crimson-gold accent)
    d.polygon(
        [
            (cx - int(head_r * 0.16), head_y + int(head_r * 0.26)),
            (cx + int(head_r * 0.16), head_y + int(head_r * 0.26)),
            (cx, head_y + int(head_r * 0.64)),
        ],
        fill=(242, 96, 86, 255),
    )

    # Crisp corner stars
    for sx, sy, sr in ((0.20, 0.22, 0.020), (0.81, 0.20, 0.017), (0.78, 0.62, 0.015), (0.21, 0.60, 0.015)):
        px, py, pr = int(size * sx), int(size * sy), max(1, int(size * sr))
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(248, 232, 186, 220))

    # Bold "NMS" badge across lower third
    font_size = int(size * 0.23)
    font = None
    for candidate in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(candidate, font_size)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()

    text = "NMS"
    bbox = d.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    tx = cx - tw // 2 - bbox[0]
    ty = int(size * 0.68) - bbox[1]
    d.text((tx + 2, ty + 2), text, font=font, fill=(6, 9, 18, 230))
    d.text((tx, ty), text, font=font, fill=(248, 232, 186, 255))
    return img


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    base = render_icon(256)
    base.save(PNG_PATH, format="PNG")
    base.save(ICO_PATH, format="ICO", sizes=[(s, s) for s in sizes])
    print(f"Wrote {ICO_PATH} ({ICO_PATH.stat().st_size} bytes) and {PNG_PATH} ({PNG_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
