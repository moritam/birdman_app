"""SNS でリンクを貼ったときのプレビュー (OGP / X カード) 用に、index.html へ meta タグを入れる。

SNS のクローラーは JavaScript を実行しないので、飛行記録のページはサーバー側で
記録に合わせたタイトル・説明・画像を埋め込んで返す。
"""

from __future__ import annotations

import html
import re

SITE_NAME = "鳥人間グランプリ"
SITE_DESCRIPTION = "機体の設計図を投稿すると、審査員の Claude が採点して推定飛行距離を計算します。あなたの機体は、どこまで飛ぶ？"

_TITLE = re.compile(r"<title>.*?</title>", re.S)


def format_distance(m: float) -> str:
    return f"{m / 1000:.2f} km" if m >= 1000 else f"{m:.2f} m"


def flight_meta(flight: dict, page_url: str, image_url: str) -> dict:
    title = f"{flight['design_name']} が {format_distance(flight['distance_m'])} 飛行！ | {SITE_NAME}"
    comment = (flight.get("evaluation") or {}).get("judge_comment", "")
    description = f"パイロット {flight['pilot_name']}・{flight['rank']} 位 / {flight['total']} 機中。{comment}"
    return {"title": title, "description": description[:200], "url": page_url, "image": image_url}


def site_meta(page_url: str) -> dict:
    return {"title": SITE_NAME, "description": SITE_DESCRIPTION, "url": page_url, "image": None}


def render(index_html: str, meta: dict) -> str:
    e = lambda v: html.escape(v, quote=True)  # noqa: E731
    tags = [
        f'<meta name="description" content="{e(meta["description"])}" />',
        f'<meta property="og:site_name" content="{e(SITE_NAME)}" />',
        '<meta property="og:type" content="website" />',
        f'<meta property="og:title" content="{e(meta["title"])}" />',
        f'<meta property="og:description" content="{e(meta["description"])}" />',
        f'<meta property="og:url" content="{e(meta["url"])}" />',
    ]
    if meta.get("image"):
        tags += [
            f'<meta property="og:image" content="{e(meta["image"])}" />',
            '<meta property="og:image:width" content="1200" />',
            '<meta property="og:image:height" content="630" />',
            '<meta name="twitter:card" content="summary_large_image" />',
        ]
    else:
        tags.append('<meta name="twitter:card" content="summary" />')
    out = _TITLE.sub(lambda _: f"<title>{e(meta['title'])}</title>", index_html, count=1)
    return out.replace("</head>", "    " + "\n    ".join(tags) + "\n  </head>", 1)
