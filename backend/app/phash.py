"""画像の知覚ハッシュ (dHash) で「ほぼ同じ絵」を見つける。

同じ設計図を拡大・縮小・再圧縮しただけの投稿は、バイト列が違うので image_key (完全一致) では
審査結果の使い回しにならず、運試しの連投に使えてしまう。そこで見た目の近さを 64bit のハッシュで測る。

今は段階導入として、近重複でも投稿は拒否せず、応答で「前の記録とほぼ同じ」と知らせるだけにする。
"""

from __future__ import annotations

import io

from PIL import Image

# このハミング距離以下を「ほぼ同じ」とみなす (64bit 中の違うビット数)
NEAR_DUPLICATE_MAX_HAMMING = 5


def dhash(data: bytes) -> int:
    """画像バイト列から 64bit の dHash を求める (行優先で、右隣の画素より明るければ 1)。"""
    with Image.open(io.BytesIO(data)) as img:
        small = img.convert("L").resize((9, 8), Image.LANCZOS)
    pixels = small.tobytes()  # L モードなので 1 画素 1 バイト
    value = 0
    for row in range(8):
        for col in range(8):
            value = (value << 1) | (pixels[row * 9 + col] > pixels[row * 9 + col + 1])
    return value


def hamming(a: int, b: int) -> int:
    """2 つのハッシュの違うビット数。"""
    return (a ^ b).bit_count()
