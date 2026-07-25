"""Path sanitisation matters here: job names arrive from webhooks."""

from __future__ import annotations

import pytest

from shortsmith.utils import clean_keyword, hash_text, safe_slug, safe_stem


@pytest.mark.parametrize(
    "raw",
    [
        "../../etc/passwd",
        "..\\..\\windows\\system32",
        "/absolute/path",
        "C:\\Users\\someone\\file",
        "name/../../../escape",
        "....//....//evil",
    ],
)
def test_safe_stem_cannot_traverse(raw):
    stem = safe_stem(raw)
    assert ".." not in stem
    assert "/" not in stem
    assert "\\" not in stem
    assert not stem.startswith(".")


def test_safe_stem_keeps_readable_names():
    assert safe_stem("episode-014_final") == "episode-014_final"
    assert safe_stem("My Episode 3") == "My-Episode-3"


def test_safe_stem_collapses_and_truncates():
    assert safe_stem("a???????b") == "a-b"
    assert len(safe_stem("x" * 500)) == 80


def test_safe_stem_empty_for_junk():
    # Callers rely on this being falsy so they can reject the job.
    assert safe_stem("...") == ""
    assert safe_stem("") == ""


def test_safe_slug_is_lowercase_and_hyphenated():
    assert safe_slug("City Skyline, Night!") == "city-skyline-night"
    assert safe_slug("") == "asset"


def test_clean_keyword_strips_social_noise():
    assert clean_keyword("  #stock  @market  ") == "stock market"
    assert clean_keyword(None) == ""


def test_hash_text_is_stable_and_short():
    assert hash_text("abc") == hash_text("abc")
    assert hash_text("abc") != hash_text("abd")
    assert len(hash_text("abc")) == 12
