"""Generate woodpdf.ico — a wood-toned document glyph (run once at build)."""

import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(__file__), "..", "woodpdf", "assets",
                   "woodpdf.ico")
PNG = os.path.join(os.path.dirname(__file__), "..", "woodpdf", "assets",
                   "woodpdf_256.png")

WOOD = (201, 138, 75)
WOOD_DARK = (140, 92, 45)
PAPER = (245, 240, 230)


def draw(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 256.0
    # rounded wood square background
    d.rounded_rectangle([8 * s, 8 * s, 248 * s, 248 * s],
                        radius=40 * s, fill=WOOD)
    # subtle grain lines
    for y in (60, 110, 160, 210):
        d.arc([20 * s, (y - 30) * s, 236 * s, (y + 30) * s],
              200, 340, fill=WOOD_DARK, width=max(int(3 * s), 1))
    # paper sheet with folded corner
    d.polygon([(72 * s, 48 * s), (160 * s, 48 * s), (192 * s, 80 * s),
               (192 * s, 208 * s), (72 * s, 208 * s)], fill=PAPER)
    d.polygon([(160 * s, 48 * s), (192 * s, 80 * s), (160 * s, 80 * s)],
              fill=(214, 205, 188))
    # text lines
    for n, y in enumerate((100, 124, 148, 172)):
        d.rounded_rectangle(
            [88 * s, y * s, (176 - (24 if n == 3 else 0)) * s, (y + 10) * s],
            radius=5 * s, fill=WOOD)
    return img


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    images = [draw(s) for s in (256, 128, 64, 48, 32, 16)]
    images[0].save(OUT, sizes=[(s, s) for s in (256, 128, 64, 48, 32, 16)],
                   append_images=images[1:])
    images[0].save(PNG)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
