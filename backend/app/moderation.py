"""パイロット名の NG ワード判定。

NG ワードの一覧はリポジトリに含めず、運営者がファイルで用意する
(BIRDMAN_NG_WORDS_FILE に、1 行 1 語の UTF-8 テキストのパスを指定。# で始まる行は無視)。
全角・半角、大文字・小文字、空白の有無の違いはまとめて判定する。
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

_SPACES = re.compile(r"[\s・._\-ー〜~]+")


def normalize(text: str) -> str:
    return _SPACES.sub("", unicodedata.normalize("NFKC", text).casefold())


def load_ng_words(path: str | Path | None) -> list[str]:
    if not path:
        return []
    words = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            word = normalize(line)
            if word:
                words.append(word)
    return words


def contains_ng_word(text: str, ng_words: list[str]) -> bool:
    target = normalize(text)
    return any(word in target for word in ng_words)
