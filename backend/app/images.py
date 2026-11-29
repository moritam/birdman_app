"""投稿画像を検査し、公開しても安全な形に作り直す。

- 本当に画像として読めるか確かめる (先頭バイトだけ偽装したファイルを弾く)
- EXIF (撮影場所の GPS など) やテキストのメタデータを取り除く
- スマホ写真の回転 (EXIF Orientation) を画素に反映する
- 長辺を MAX_SIDE_PX までに縮める (Claude 側でもいずれ縮小されるため)
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps

MAX_SIDE_PX = 2000
MAX_PIXELS = 40_000_000  # これを超える画像は開かない (解凍爆弾対策)
# Claude API の画像の上限は 5MB。base64 にすると 4/3 倍になるので、その後も収まる大きさにする
MAX_OUTPUT_BYTES = 3_750_000

# 入力形式 → (保存形式, media_type, 拡張子)。GIF は 1 フレーム目を PNG にする
OUTPUT = {
    "JPEG": ("JPEG", "image/jpeg", "jpg"),
    "PNG": ("PNG", "image/png", "png"),
    "WEBP": ("WEBP", "image/webp", "webp"),
    "GIF": ("PNG", "image/png", "png"),
}


class InvalidImage(Exception):
    """画像として扱えないとき。message は利用者に見せてよい文言。"""


@dataclass
class CleanImage:
    data: bytes
    media_type: str
    ext: str


def sanitize(data: bytes) -> CleanImage:
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        if fmt not in OUTPUT:
            raise InvalidImage("PNG・JPEG・GIF・WebP の画像を選んでください。")
        if img.width * img.height > MAX_PIXELS:
            raise InvalidImage("画像のサイズ (縦横の画素数) が大きすぎます。")
        img.load()
        img = ImageOps.exif_transpose(img)
    except InvalidImage:
        raise
    except Exception as e:  # Pillow は壊れたファイルで様々な例外を投げる
        raise InvalidImage("画像を読み込めませんでした。別の画像でお試しください。") from e

    img.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
    out_fmt, media_type, ext = OUTPUT[fmt]

    img = _to_saveable_mode(img, out_fmt)
    encoded = _encode(img, out_fmt)
    if len(encoded) > MAX_OUTPUT_BYTES:
        # 写真を PNG で投稿したときなどは JPEG にし、収まるまで画質を下げる
        flat = _flatten(img)
        for quality in (85, 70, 50):
            encoded = _encode(flat, "JPEG", quality)
            if len(encoded) <= MAX_OUTPUT_BYTES:
                break
        else:
            raise InvalidImage("画像を小さくできませんでした。別の画像でお試しください。")
        media_type, ext = "image/jpeg", "jpg"
    return CleanImage(encoded, media_type, ext)


def _has_alpha(img: Image.Image) -> bool:
    return img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info


def _to_saveable_mode(img: Image.Image, fmt: str) -> Image.Image:
    if fmt == "JPEG":
        return img if img.mode in ("RGB", "L") else _flatten(img)
    if fmt == "WEBP":
        target = "RGBA" if _has_alpha(img) else "RGB"
        return img if img.mode == target else img.convert(target)
    # PNG
    if img.mode in ("RGB", "RGBA", "L", "LA", "P"):
        return img
    return img.convert("RGBA" if _has_alpha(img) else "RGB")


def _encode(img: Image.Image, fmt: str, quality: int = 90) -> bytes:
    buf = io.BytesIO()
    # exif / pnginfo を渡さないので、メタデータは書き出されない
    options = {"JPEG": {"quality": quality}, "WEBP": {"quality": quality}, "PNG": {"optimize": True}}[fmt]
    img.save(buf, fmt, **options)
    return buf.getvalue()


def _flatten(img: Image.Image) -> Image.Image:
    """透明部分を白で塗りつぶして RGB にする。"""
    if _has_alpha(img):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", img.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return img.convert("RGB")
