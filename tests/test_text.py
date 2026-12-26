import pytest

from spi.text import stable_prefix


def test_t01_empty():
    assert stable_prefix("") == ""


def test_t02_drops_unfinished_word():
    assert stable_prefix("explain the funct") == "explain the"


@pytest.mark.parametrize("text", ["explain the ", "explain the\n", "explain the \n\t "])
def test_t03_strips_trailing_whitespace(text):
    assert stable_prefix(text) == "explain the"


@pytest.mark.parametrize(
    ("text", "expected"),
    [("関数を説明して。それか", "関数を説明して。"), ("まず、テス", "まず、")],
)
def test_t04_japanese_punctuation(text, expected):
    assert stable_prefix(text) == expected


def test_t05_short_text_without_boundary():
    assert stable_prefix("funct", holdback=8) == ""


def test_t06_long_text_without_boundary():
    text = "あ" * 100
    assert stable_prefix(text, holdback=8) == "あ" * 92


def test_t07_boundary_too_far_back():
    text = "see " + "x" * 100
    assert stable_prefix(text, holdback=8) == text[:-8]


@pytest.mark.parametrize(
    "text",
    ["explain  this\n\ncode()", "これは。長い文章です、たぶん", "a" * 50 + " b", "   "],
)
def test_t08_always_a_prefix(text):
    for end in range(len(text) + 1):
        assert text[:end].startswith(stable_prefix(text[:end]))
