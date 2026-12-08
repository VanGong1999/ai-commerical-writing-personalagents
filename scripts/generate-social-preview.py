#!/usr/bin/env python3
"""Generate GitHub social preview image (1280x640)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1280, 640
OUT = Path(__file__).resolve().parents[1] / "docs-public" / "assets" / "social-preview.png"

TITLE = "AI Commercial Writing"
TAGLINE = "Build your own team of always-on AI writing colleagues."

# Atmosphere: ink desk / writing studio — not purple gradient defaults.
BG_TOP = (18, 24, 32)
BG_BOTTOM = (32, 42, 54)
ACCENT = (201, 162, 99)  # warm brass
TITLE_COLOR = (244, 240, 232)
TAGLINE_COLOR = (186, 194, 204)
RULE_COLOR = (201, 162, 99, 220)

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Avenir Next.ttc",
    "/System/Library/Fonts/Avenir Next.ttc",
    "/System/Library/Fonts/Supplemental/GillSans.ttc",
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]


def load_font(size: int, index: int = 0) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        p = Path(path)
        if not p.exists():
            continue
        try:
            return ImageFont.truetype(str(p), size=size, index=index)
        except OSError:
            try:
                return ImageFont.truetype(str(p), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def draw_background(img: Image.Image) -> None:
    pixels = img.load()
    assert pixels is not None
    for y in range(HEIGHT):
        t = y / (HEIGHT - 1)
        color = lerp(BG_TOP, BG_BOTTOM, t)
        for x in range(WIDTH):
            # Soft vignette toward edges
            nx = abs(x - WIDTH / 2) / (WIDTH / 2)
            ny = abs(y - HEIGHT / 2) / (HEIGHT / 2)
            edge = max(nx, ny) ** 2
            shade = 1.0 - 0.18 * edge
            pixels[x, y] = (
                int(color[0] * shade),
                int(color[1] * shade),
                int(color[2] * shade),
            )


def main() -> None:
    img = Image.new("RGB", (WIDTH, HEIGHT))
    draw_background(img)
    draw = ImageDraw.Draw(img, "RGBA")

    title_font = load_font(72, index=1)
    tag_font = load_font(32, index=0)
    eyebrow_font = load_font(22, index=0)

    margin_x = 96
    center_y = HEIGHT // 2 - 24

    eyebrow = "OPEN SOURCE · LOCAL MULTI-AGENT WORKSPACE"
    draw.text((margin_x, center_y - 110), eyebrow, font=eyebrow_font, fill=ACCENT)

    draw.text((margin_x, center_y - 60), TITLE, font=title_font, fill=TITLE_COLOR)

    # Accent rule under title
    title_bbox = draw.textbbox((margin_x, center_y - 60), TITLE, font=title_font)
    rule_y = title_bbox[3] + 18
    draw.rectangle((margin_x, rule_y, margin_x + 96, rule_y + 3), fill=RULE_COLOR)

    draw.text((margin_x, rule_y + 28), TAGLINE, font=tag_font, fill=TAGLINE_COLOR)

    # Subtle right-side mark: stacked "colleague" dots suggesting a small team
    mark_x = WIDTH - 180
    mark_y = HEIGHT // 2 - 40
    for i, r in enumerate((10, 8, 8)):
        ox = mark_x + (i % 2) * 28
        oy = mark_y + i * 36
        draw.ellipse((ox - r, oy - r, ox + r, oy + r), outline=ACCENT, width=2)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, format="PNG", optimize=True)
    print(f"Wrote {OUT} ({WIDTH}x{HEIGHT})")


if __name__ == "__main__":
    main()
