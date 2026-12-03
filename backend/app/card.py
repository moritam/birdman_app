"""記録のシェア用カード画像 (1200×630・SNS のプレビューの標準サイズ) を作る。

画面と同じライブポスター風: 黒地に生成りの紙、血のような赤。
フォントはリポジトリに同梱した Dela Gothic One (日本語) と Anton (英数字)。どちらも SIL OFL。
"""

from __future__ import annotations

import io
import math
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


# 対決カード用。審査の軸は judge.SCORE_KEYS と同じ順
SCORE_ORDER = ["wing_area", "aspect_ratio", "structure", "weight_balance", "stability", "propulsion"]
RIVAL_BLUE = (64, 120, 200)


def _paste_design(img: Image.Image, image_path: Path | None, box: tuple[int, int, int, int]) -> None:
    """box (x, y, w, h) の紙の内側に設計図を収めて貼る。画像が無くても壊れていても紙だけは出す。"""
    px, py, pw, ph = box
    if image_path and image_path.is_file():
        try:
            with Image.open(image_path) as design:
                design = design.convert("RGB")
                design.thumbnail((pw - 40, ph - 40))
                img.paste(design, (px + (pw - design.width) // 2, py + (ph - design.height) // 2))
        except OSError:
            pass


def _radar_points(center: tuple[int, int], radius: float, scores: dict) -> list[tuple[float, float]]:
    """6 軸のレーダーの頂点。真上から時計回り。scores は 0〜10。"""
    points = []
    for i, key in enumerate(SCORE_ORDER):
        angle = -math.pi / 2 + i * (2 * math.pi / len(SCORE_ORDER))
        r = radius * (scores.get(key, 0) / 10)
        points.append((center[0] + r * math.cos(angle), center[1] + r * math.sin(angle)))
    return points


def _draw_radar(img: Image.Image, center: tuple[int, int], radius: int,
                scores_a: dict, scores_b: dict) -> None:
    """2 機の採点を重ねたレーダー。A が赤、B が青。"""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    full = _radar_points(center, radius, {k: 10 for k in SCORE_ORDER})
    for frac in (0.25, 0.5, 0.75, 1.0):
        ring = _radar_points(center, radius * frac, {k: 10 for k in SCORE_ORDER})
        d.polygon(ring, outline=STEEL + (110,), width=1)
    for p in full:
        d.line([center, p], fill=STEEL + (110,), width=1)
    for scores, color in ((scores_b, RIVAL_BLUE), (scores_a, BLOOD)):
        pts = _radar_points(center, radius, scores)
        d.polygon(pts, fill=color + (70,))
        d.line(pts + [pts[0]], fill=color + (255,), width=3)
    img.paste(overlay, (0, 0), overlay)


def _versus_side(img: Image.Image, draw: ImageDraw.ImageDraw, flight: dict,
                 image_path: Path | None, px: int, winner: bool) -> None:
    """対決カードの片側 (設計図の紙・機体名・距離・パイロット名)。px は紙の左端。"""
    py, pw, ph = 96, 400, 360
    if winner:
        draw.text((px + pw / 2, 62), "WINNER", font=_font("rock", 26), fill=BLOOD, anchor="ma")
    draw.rectangle((px + 10, py + 10, px + pw + 10, py + ph + 10), fill=BLOOD)
    draw.rectangle((px, py, px + pw, py + ph), fill=PAPER, outline=INK, width=4)
    _paste_design(img, image_path, (px, py, pw, ph))
    if flight.get("glyph"):
        _seal(img, flight["glyph"], (px + pw - 10, py + ph - 10))
    name, f = _fit(draw, flight["design_name"], "display", 34, 20, pw)
    draw.text((px, 468), name, font=f, fill=PAPER)
    dist, f = _fit(draw, format_distance(flight["distance_m"]), "rock", 58, 34, pw)
    draw.text((px - 2, 508), dist, font=f, fill=BLOOD if winner else PAPER)
    pilot, f = _fit(draw, f"パイロット {flight['pilot_name']}", "display", 20, 14, pw)
    draw.text((px, 574), pilot, font=f, fill=STEEL)


def render_versus_card(flight: dict, opponent: dict,
                       image_path: Path | None, opponent_image_path: Path | None) -> bytes:
    """対決 (ゴースト飛行) のシェア用カード画像。左が flight、右が opponent。"""
    img = Image.new("RGB", (W, H), INK)
    draw = ImageDraw.Draw(img)

    _spaced(draw, (60, 30), "BIRDMEN GRAND PRIX", _font("rock", 28), BLOOD, 6)
    draw.text((W - 60, 26), "対決", font=_font("display", 30), fill=PAPER, anchor="ra")

    diff = flight["distance_m"] - opponent["distance_m"]
    _versus_side(img, draw, flight, image_path, 60, diff > 0)
    _versus_side(img, draw, opponent, opponent_image_path, W - 60 - 400, diff < 0)
    draw = ImageDraw.Draw(img)  # _draw_radar が画像を作り替えるので、描画オブジェクトは取り直す

    # 中央: VS と、2 機の採点を重ねたレーダー
    draw.text((W / 2, 104), "VS", font=_font("rock", 96), fill=PAPER, anchor="ma")
    _draw_radar(img, (W // 2, 322), 92,
                flight["evaluation"]["scores"], opponent["evaluation"]["scores"])
    draw = ImageDraw.Draw(img)
    for i, (f_, color) in enumerate(((flight, BLOOD), (opponent, RIVAL_BLUE))):
        y = 428 + i * 24
        draw.rectangle((W / 2 - 110, y + 3, W / 2 - 96, y + 17), fill=color)
        name, fnt = _fit(draw, f_["design_name"], "display", 18, 12, 196)
        draw.text((W / 2 - 88, y), name, font=fnt, fill=PAPER)

    # 判定
    if diff == 0:
        verdict, sub = "引き分け", "まったく同距離"
    else:
        winner = flight if diff > 0 else opponent
        verdict, sub = f"{winner['design_name']} の勝利", f"{format_distance(abs(diff))} 差"
    text, f = _fit(draw, verdict, "display", 32, 18, 560)
    draw.text((W / 2, 500), text, font=f, fill=PAPER, anchor="ma")
    draw.text((W / 2, 548), sub, font=_font("display", 24), fill=BLOOD, anchor="ma")

    draw.rectangle((0, H - 14, W, H), fill=BLOOD)

    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()
