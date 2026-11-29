import pytest

from app.glyph import is_single_glyph


@pytest.mark.parametrize("text", [
    "風", "A", "★", "が", "が",  # 結合文字の濁点
    "👍🏽", "👨‍👩‍👧", "🇯🇵", "❤️", "🏴󠁧󠁢󠁳󠁣󠁴󠁿",
])
def test_single_glyph_is_accepted(text):
    assert is_single_glyph(text)


@pytest.mark.parametrize("text", [
    "", "風雲", "AB", " ", "風 ", "\n", "‍", "゙", "👍‍", "🇯🇵🇺🇸", "\u0000", "a" * 20,
])
def test_other_text_is_rejected(text):
    assert not is_single_glyph(text)
