"""近重複検知 (dHash) のテスト。"""

import io
import random

from PIL import Image, ImageDraw

from app.phash import NEAR_DUPLICATE_MAX_HAMMING, dhash, hamming


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def wing_drawing(size=(200, 120)) -> Image.Image:
    """白地に黒い翼の線と胴体を描いた、構造のある絵。"""
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    w, h = size
    d.line([(w * 0.05, h * 0.55), (w * 0.5, h * 0.35), (w * 0.95, h * 0.55)], fill="black", width=max(2, w // 40))
    d.ellipse([w * 0.4, h * 0.4, w * 0.6, h * 0.7], fill="black")
    return img


def noise_image(seed=1, size=(200, 120)) -> Image.Image:
    rnd = random.Random(seed)
    img = Image.new("L", size)
    img.putdata([rnd.randrange(256) for _ in range(size[0] * size[1])])
    return img.convert("RGB")


def test_same_image_has_same_hash():
    data = png_bytes(wing_drawing())
    assert hamming(dhash(data), dhash(data)) == 0


def test_enlarged_image_is_near_duplicate():
    base = wing_drawing()
    big = base.resize((base.width * 2, base.height * 2), Image.LANCZOS)
    assert hamming(dhash(png_bytes(base)), dhash(png_bytes(big))) <= NEAR_DUPLICATE_MAX_HAMMING


def test_different_image_is_far():
    assert hamming(dhash(png_bytes(wing_drawing())), dhash(png_bytes(noise_image()))) > NEAR_DUPLICATE_MAX_HAMMING


def test_hamming_basics():
    assert hamming(0, 0) == 0
    assert hamming(0b1011, 0b0001) == 2
    assert hamming(0, (1 << 64) - 1) == 64
