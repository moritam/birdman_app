"""記録のシェア用カード画像 (1200×630・SNS のプレビューの標準サイズ) を作る。

画面と同じライブポスター風: 黒地に生成りの紙、血のような赤。
フォントはリポジトリに同梱した Dela Gothic One (日本語) と Anton (英数字)。どちらも SIL OFL。
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
INK = (13, 13, 13)
PAPER = (237, 230, 214)
BLOOD = (200, 16, 46)
STEEL = (138, 133, 123)
SHADOW_TEXT = (40, 12, 16)

FONT_DIR = Path(__file__).resolve().parent / "fonts"
TYPE_LABELS = {"glider": "グライダー", "human_powered_prop": "人力プロペラ機", "other": "その他"}
FAILURE_LABELS = {
    "none": "安定飛行", "stall": "失速", "spiral": "きりもみ", "nosedive": "急降下", "breakup": "空中分解",
}


@lru_cache(maxsize=32)
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    file = {"display": "DelaGothicOne-Regular.ttf", "rock": "Anton-Regular.ttf"}[name]
    return ImageFont.truetype(str(FONT_DIR / file), size)


def format_distance(m: float) -> str:
    return f"{m / 1000:.2f} km" if m >= 1000 else f"{m:.2f} m"


def _fit(draw: ImageDraw.ImageDraw, text: str, font: str, size: int, min_size: int, width: int):
    """幅に収まるまで文字を小さくし、それでも入らなければ末尾を … にする。"""
    for s in range(size, min_size - 1, -2):
        f = _font(font, s)
        if draw.textlength(text, font=f) <= width:
            return text, f
    f = _font(font, min_size)
    while text and draw.textlength(text + "…", font=f) > width:
        text = text[:-1]
    return text + "…", f


def _spaced(draw: ImageDraw.ImageDraw, xy, text: str, font, fill, spacing: float) -> None:
    """字間を空けて描く (英字のラベル用)。"""
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + spacing


def _has_glyph(font: ImageFont.FreeTypeFont, text: str) -> bool:
    """フォントにその文字の字形があるか (無い文字は豆腐 (□) と同じ形になる)。"""
    def shape(t: str) -> bytes:
        mask = font.getmask(t)
        return bytes(mask) + bytes(mask.size)
    return shape(text) != shape("\uffff")


def _seal(img: Image.Image, char: str, center: tuple[int, int]) -> None:
    """「文字から設計」の文字を、少し傾けた赤い判子にして押す。フォントに無い文字なら押さない。"""
    font = _font("display", 72)
    if not _has_glyph(font, char):
        return
    size = 112
    seal = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(seal)
    d.rectangle((4, 4, size - 5, size - 5), fill=BLOOD + (255,), outline=PAPER + (255,), width=4)
    d.text((size / 2, size / 2), char, font=font, fill=PAPER + (255,), anchor="mm")
    seal = seal.rotate(-8, resample=Image.BICUBIC, expand=True)
    img.paste(seal, (center[0] - seal.width // 2, center[1] - seal.height // 2), seal)


def render_card(flight: dict, image_path: Path | None) -> bytes:
    img = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(img)

    # 背景に大きく刷った英字
    draw.text((540, 250), "BIRDMEN", font=_font("rock", 300), fill=SHADOW_TEXT)

    # 左: 投稿された設計図を、ずらした赤い影つきの紙に載せる
    px, py, pw, ph = 60, 80, 450, 450
    draw.rectangle((px + 10, py + 10, px + pw + 10, py + ph + 10), fill=BLOOD)
    draw.rectangle((px, py, px + pw, py + ph), fill=PAPER, outline=INK, width=4)
    if image_path and image_path.is_file():
        try:
            with Image.open(image_path) as design:
                design = design.convert("RGB")
                design.thumbnail((pw - 40, ph - 40))
                img.paste(design, (px + (pw - design.width) // 2, py + (ph - design.height) // 2))
        except OSError:
            pass  # 画像が壊れていても、カードは文字だけで出す
    if flight.get("glyph"):
        _seal(img, flight["glyph"], (px + pw - 10, py + ph - 10))

    # 右: 記録
    x, width = 570, W - 570 - 60
    _spaced(draw, (x, 70), "BIRDMEN GRAND PRIX", _font("rock", 30), BLOOD, 6)

    name, f = _fit(draw, flight["design_name"], "display", 60, 34, width)
    draw.text((x, 120), name, font=f, fill=PAPER)

    dist, f = _fit(draw, format_distance(flight["distance_m"]), "rock", 170, 90, width)
    draw.text((x - 4, 200), dist, font=f, fill=BLOOD)

    draw.text((x, 425), f"{flight['rank']} 位", font=_font("display", 44), fill=PAPER)
    rank_w = draw.textlength(f"{flight['rank']} 位", font=_font("display", 44))
    draw.text((x + rank_w + 14, 440), f"/ {flight['total']} 機中", font=_font("display", 26), fill=STEEL)

    pilot, f = _fit(draw, f"パイロット {flight['pilot_name']}", "display", 26, 18, width)
    draw.text((x, 495), pilot, font=f, fill=PAPER)
    meta = f"{TYPE_LABELS.get(flight['aircraft_type'], 'その他')}・{FAILURE_LABELS.get(flight['failure'], '')}"
    draw.text((x, 538), meta, font=_font("display", 20), fill=STEEL)

    # 下端の赤い帯
    draw.rectangle((0, H - 14, W, H), fill=BLOOD)

    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()
