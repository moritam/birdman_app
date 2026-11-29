"""「文字から設計」の文字 (1 文字) の検査。

フロントエンドは入力の先頭の 1 文字 (書記素) を送ってくる。絵文字の ZWJ 結合や国旗、濁点などの
結合文字も見た目は 1 文字なので通し、2 文字以上や空白・制御文字は通さない。
"""

from __future__ import annotations

import unicodedata

MAX_CODEPOINTS = 16  # 家族の絵文字などの長い結合でも収まる長さ
ZWJ = "‍"


def _extends(ch: str) -> bool:
    """前の文字にくっついて 1 文字を作る符号 (結合文字・異体字セレクタ・肌の色)。"""
    cp = ord(ch)
    return (unicodedata.category(ch) in ("Mn", "Me", "Mc")
            or 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF
            or 0x1F3FB <= cp <= 0x1F3FF
            or 0xE0020 <= cp <= 0xE007F)  # 旗のタグ文字


def is_single_glyph(text: str) -> bool:
    if not text or len(text) > MAX_CODEPOINTS:
        return False
    bases = 0
    regional = 0
    after_zwj = False
    for ch in text:
        cat = unicodedata.category(ch)
        if ch == ZWJ:
            if bases == 0:
                return False
            after_zwj = True
            continue
        if _extends(ch):
            if bases == 0:
                return False
            continue
        if cat[0] in ("C", "Z"):  # 制御文字・空白・未割り当てなど
            return False
        if 0x1F1E6 <= ord(ch) <= 0x1F1FF:  # 国旗は地域指示記号 2 つで 1 文字
            regional += 1
            if regional % 2 == 0:
                continue
        if after_zwj:
            after_zwj = False
            continue
        bases += 1
    return bases == 1 and not after_zwj
