import io
import random

import pytest
from PIL import Image

from app.images import MAX_OUTPUT_BYTES, MAX_SIDE_PX, InvalidImage, sanitize

GPS_IFD = 0x8825
ORIENTATION = 0x0112


def encode(img: Image.Image, fmt: str, **options) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt, **options)
    return buf.getvalue()


def open_clean(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


def test_strips_gps_from_jpeg():
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"
    exif[GPS_IFD] = {1: "N", 2: (35.0, 39.0, 29.0)}
    data = encode(Image.new("RGB", (80, 60), "white"), "JPEG", exif=exif)
    assert open_clean(data).getexif().get(GPS_IFD) is not None  # 前提: 元画像には位置情報がある

    clean = sanitize(data)
    out = open_clean(clean.data)
    assert clean.media_type == "image/jpeg" and clean.ext == "jpg"
    assert len(out.getexif()) == 0
    assert b"Exif" not in clean.data


def test_applies_orientation_before_dropping_exif():
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # 時計回りに 90 度回して表示する写真
    data = encode(Image.new("RGB", (80, 40), "white"), "JPEG", exif=exif)
    assert open_clean(sanitize(data).data).size == (40, 80)


def test_strips_png_text_chunks():
    from PIL.PngImagePlugin import PngInfo
    info = PngInfo()
    info.add_text("Comment", "secret location")
    clean = sanitize(encode(Image.new("RGB", (10, 10)), "PNG", pnginfo=info))
    assert b"secret location" not in clean.data


def test_downscales_large_images():
    clean = sanitize(encode(Image.new("RGB", (4000, 1000), "white"), "PNG"))
    assert open_clean(clean.data).size == (MAX_SIDE_PX, 500)


@pytest.mark.parametrize("img,fmt,media_type", [
    (Image.new("P", (20, 20)), "GIF", "image/png"),  # GIF は 1 フレーム目を PNG に
    (Image.new("RGBA", (20, 20), (0, 0, 0, 0)), "WEBP", "image/webp"),
    (Image.new("LA", (20, 20)), "PNG", "image/png"),
    (Image.new("CMYK", (20, 20)), "JPEG", "image/jpeg"),
])
def test_supported_formats_and_modes(img, fmt, media_type):
    clean = sanitize(encode(img, fmt))
    assert clean.media_type == media_type
    assert open_clean(clean.data).format == media_type.split("/")[1].upper().replace("JPG", "JPEG")


def test_noisy_png_falls_back_to_jpeg_under_limit():
    # ランダムな画素の PNG は圧縮が効かず 5MB を超える → JPEG に切り替わる
    side = 1800
    noisy = Image.frombytes("RGB", (side, side), random.Random(0).randbytes(side * side * 3))
    clean = sanitize(encode(noisy, "PNG", compress_level=1))
    assert clean.media_type == "image/jpeg"
    assert len(clean.data) <= MAX_OUTPUT_BYTES


@pytest.mark.parametrize("data", [
    b"",
    b"not an image",
    b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
    encode(Image.new("RGB", (10, 10)), "BMP"),
])
def test_rejects_invalid_or_unsupported(data):
    with pytest.raises(InvalidImage):
        sanitize(data)


def test_rejects_too_many_pixels():
    with pytest.raises(InvalidImage, match="大きすぎます"):
        sanitize(encode(Image.new("1", (8000, 6000)), "PNG"))
