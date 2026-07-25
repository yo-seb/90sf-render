"""Caption layout — the part most likely to regress visibly."""

from __future__ import annotations

import random

from PIL import Image

from shortsmith.captions.group import group_words, split_lines
from shortsmith.captions.render import CaptionRenderer, highlight_index, load_font
from shortsmith.config import CaptionConfig


# ── grouping ─────────────────────────────────────────────────────────────────
def test_groups_cover_words_in_order(words):
    config = CaptionConfig()
    groups = group_words(words("one two three four five six seven"), 10.0, config)

    assert groups
    rendered = " ".join(group.text for group in groups)
    assert rendered == "one two three four five six seven"


def test_groups_are_monotonic_and_in_range(words):
    config = CaptionConfig()
    groups = group_words(words("alpha bravo charlie delta echo foxtrot"), 5.0, config)

    for group in groups:
        assert group.end > group.start
        assert group.end <= 5.0
    for earlier, later in zip(groups, groups[1:], strict=False):
        assert later.start >= earlier.start


def test_groups_respect_word_and_char_limits(words):
    config = CaptionConfig(max_words_per_group=4, min_words_per_group=4, max_group_chars=999)
    groups = group_words(words("a b c d e f g h"), 20.0, config, rng=random.Random(0))

    assert all(len(group.text.split()) <= 4 for group in groups)


def test_words_past_duration_are_dropped(words):
    config = CaptionConfig()
    groups = group_words(words("one two three four five six", per_word=1.0), 2.5, config)

    assert all(group.start < 2.5 for group in groups)
    assert "six" not in " ".join(group.text for group in groups)


def test_punctuation_closes_a_group(words):
    config = CaptionConfig(max_words_per_group=99, max_group_seconds=999, max_group_chars=999)
    timings = words("hello there. next sentence")
    groups = group_words(timings, 10.0, config, rng=random.Random(0))

    assert groups[0].text == "hello there."


def test_empty_input_gives_no_groups():
    assert group_words([], 10.0, CaptionConfig()) == []


# ── line splitting ───────────────────────────────────────────────────────────
def test_split_lines_keeps_short_text_on_one_line():
    assert split_lines(["A", "B", "C"], 2) == [["A", "B", "C"]]


def test_split_lines_balances_and_respects_max():
    lines = split_lines(["A", "B", "C", "D", "E"], 2)
    assert len(lines) == 2
    assert sum(len(line) for line in lines) == 5
    # Balanced means no line is more than one word longer than another.
    assert abs(len(lines[0]) - len(lines[1])) <= 1


def test_split_lines_never_exceeds_max_lines():
    for count in range(1, 15):
        words_in = [f"W{i}" for i in range(count)]
        for max_lines in (1, 2, 3):
            lines = split_lines(words_in, max_lines)
            assert len(lines) <= max_lines
            assert [word for line in lines for word in line] == words_in


# ── highlight selection ──────────────────────────────────────────────────────
def test_highlight_prefers_the_first_number():
    assert highlight_index(["I", "SAVED", "$4,000", "FAST"]) == 2
    assert highlight_index(["UP", "12%", "THIS", "YEAR"]) == 1


def test_highlight_falls_back_to_last_word():
    assert highlight_index(["NO", "FIGURES", "HERE"]) == 2


def test_highlight_can_be_disabled():
    assert highlight_index(["SAVED", "$400"], highlight_numbers=False) == 1


def test_highlight_handles_empty():
    assert highlight_index([]) == -1


# ── rendering ────────────────────────────────────────────────────────────────
def test_render_produces_a_transparent_png(tmp_path):
    renderer = CaptionRenderer(CaptionConfig(), (1080, 1920), tmp_path)
    path = renderer.render("SAVED $4,000 IN ONE MONTH")

    assert path.exists()
    with Image.open(path) as image:
        assert image.mode == "RGBA"
        assert image.width == int(1080 * CaptionConfig().canvas_width_fraction)
        # Something was actually drawn.
        assert image.getbbox() is not None


def test_render_is_cached(tmp_path):
    renderer = CaptionRenderer(CaptionConfig(), (1080, 1920), tmp_path)
    first = renderer.render("REPEATED TEXT")
    mtime = first.stat().st_mtime_ns
    second = renderer.render("REPEATED TEXT")

    assert first == second
    assert second.stat().st_mtime_ns == mtime


def test_long_text_shrinks_to_fit_the_safe_width(tmp_path):
    config = CaptionConfig()
    renderer = CaptionRenderer(config, (1080, 1920), tmp_path)

    _font, _lines, big = renderer.fit(["HI"])
    _font, _lines, small = renderer.fit(["EXTRAORDINARILY", "INCOMPREHENSIBLE", "PRONUNCIATION"])

    assert big == config.font_size
    assert small < big
    assert small >= config.min_font_size


def test_fit_never_shrinks_below_the_minimum(tmp_path):
    config = CaptionConfig(font_size=80, min_font_size=60)
    renderer = CaptionRenderer(config, (1080, 1920), tmp_path)

    _font, _lines, size = renderer.fit(["W" * 120])
    assert size >= config.min_font_size


def test_fitted_lines_fit_inside_the_safe_width(tmp_path):
    """The whole point of the shrink loop — verify it actually achieves it."""
    renderer = CaptionRenderer(CaptionConfig(), (1080, 1920), tmp_path)
    font, lines, size = renderer.fit(["SAVING", "MONEY", "EVERY", "SINGLE", "MONTH"])

    if size > CaptionConfig().min_font_size:
        for line in lines:
            assert renderer.line_width(line, font) <= renderer.safe_width


def test_rendered_image_is_within_the_canvas(tmp_path):
    """Guards the italic-overhang bug: no ink may touch the canvas edge."""
    renderer = CaptionRenderer(CaptionConfig(), (1080, 1920), tmp_path)
    path = renderer.render("WAY WAY WAY")

    with Image.open(path) as image:
        left, top, right, bottom = image.getbbox()
        assert left > 0
        assert right < image.width
        assert top > 0
        assert bottom < image.height


def test_uppercase_can_be_turned_off(tmp_path):
    lower = CaptionRenderer(CaptionConfig(uppercase=False), (1080, 1920), tmp_path)
    upper = CaptionRenderer(CaptionConfig(uppercase=True), (1080, 1920), tmp_path)

    assert lower.render("mixed Case").name != upper.render("mixed Case").name


def test_caption_config_scales_with_frame_size():
    config = CaptionConfig()
    half = config.scaled_for(540, 960)

    assert half.font_size == round(config.font_size * 0.5)
    assert half.stroke_width >= 1
    # The reference size is returned unchanged.
    assert config.scaled_for(1080, 1920) is config


def test_load_font_falls_back_when_nothing_matches():
    font = load_font(("/definitely/not/a/font.ttf",), 40)
    assert font is not None
