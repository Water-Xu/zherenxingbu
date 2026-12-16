# -*- coding: utf-8 -*-
from pathlib import Path

from PIL import Image, ImageDraw

BLUE_TOP = (74, 134, 245)
BLUE_BOTTOM = (31, 91, 216)


def _background(size: int) -> Image.Image:
    grad = Image.new("RGB", (1, size))
    for y in range(size):
        ratio = y / max(1, size - 1)
        grad.putpixel(
            (0, y),
            tuple(
                int(BLUE_TOP[i] + (BLUE_BOTTOM[i] - BLUE_TOP[i]) * ratio)
                for i in range(3)
            ),
        )
    return grad.resize((size, size))


def _rounded_mask(size: int) -> Image.Image:
    scale = 4
    big = Image.new("L", (size * scale, size * scale), 0)
    draw = ImageDraw.Draw(big)
    pad = max(1, size // 16) * scale
    radius = int(size * scale * 0.24)
    draw.rounded_rectangle(
        (pad, pad, size * scale - pad - 1, size * scale - pad - 1),
        radius=radius,
        fill=255,
    )
    return big.resize((size, size), Image.LANCZOS)


def _check(size: int) -> Image.Image:
    scale = 4
    layer = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    s = size * scale
    width = max(scale, int(s * 0.115))
    points = [
        (s * 0.28, s * 0.52),
        (s * 0.44, s * 0.68),
        (s * 0.74, s * 0.34),
    ]
    draw.line(points, fill=(255, 255, 255, 255), width=width, joint="curve")
    for point in points:
        r = width / 2
        draw.ellipse(
            (point[0] - r, point[1] - r, point[0] + r, point[1] + r),
            fill=(255, 255, 255, 255),
        )
    return layer.resize((size, size), Image.LANCZOS)


def build(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    img.paste(_background(size), (0, 0), _rounded_mask(size))
    img.alpha_composite(_check(size))
    return img


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "assets"
    out_dir.mkdir(exist_ok=True)
    images = [build(size) for size in (16, 32, 48, 64, 128, 256)]
    ico_path = out_dir / "icon.ico"
    images[-1].save(ico_path, format="ICO", sizes=[(im.width, im.height) for im in images])
    images[-1].save(out_dir / "icon.png")
    try:
        icns = [build(size) for size in (16, 32, 64, 128, 256, 512, 1024)]
        icns[-1].save(out_dir / "icon.icns", format="ICNS", append_images=icns[:-1])
    except Exception as exc:
        print("icon.icns skipped: %s" % exc)
    print(ico_path)


if __name__ == "__main__":
    main()
