"""Plan normalisation: the plan must always cover the audio, in order."""

from __future__ import annotations

import random

import pytest

from shortsmith.models import Job, VisualSegment
from shortsmith.plan import build_plan


def make_job(tmp_path, **kwargs) -> Job:
    audio = tmp_path / "voice.mp3"
    audio.write_bytes(b"\0")
    kwargs.setdefault("name", "ep-001")
    return Job(audio=audio, **kwargs)


def test_plan_covers_the_full_duration(tmp_path, config):
    config.providers.fallback_keywords = ["one", "two", "three", "four", "five", "six"]
    job = make_job(tmp_path)

    plan = build_plan(job, 30.0, config)

    assert plan
    assert plan[0].start == 0.0
    assert plan[-1].end >= 30.0 - config.video.max_segment


def test_segments_are_contiguous_and_ordered(tmp_path, config):
    config.providers.fallback_keywords = ["a", "b", "c", "d", "e", "f", "g", "h"]
    plan = build_plan(make_job(tmp_path), 40.0, config)

    for earlier, later in zip(plan, plan[1:], strict=False):
        assert later.start == pytest.approx(earlier.end, abs=0.01)


def test_segment_lengths_respect_the_configured_range(tmp_path, config):
    config.providers.fallback_keywords = ["a", "b", "c", "d", "e", "f"]
    plan = build_plan(make_job(tmp_path), 25.0, config)

    # The final segment is clipped to the audio end, so exclude it.
    for segment in plan[:-1]:
        assert (
            config.video.min_segment - 0.01 <= segment.duration <= config.video.max_segment + 0.01
        )


def test_supplied_plan_is_used_and_retimed(tmp_path, config):
    job = make_job(
        tmp_path,
        visual_plan=[
            VisualSegment(0.0, 4.0, "city skyline"),
            VisualSegment(4.0, 8.0, "ocean waves"),
        ],
    )

    plan = build_plan(job, 8.0, config)

    assert [segment.keyword for segment in plan] == ["city skyline", "ocean waves"]
    assert plan[0].start == 0.0
    assert plan[-1].end == pytest.approx(8.0, abs=0.01)


def test_short_supplied_plan_is_extended_with_keywords(tmp_path, config):
    job = make_job(
        tmp_path,
        visual_plan=[VisualSegment(0.0, 4.0, "opening shot")],
        keywords=["second topic", "third topic"],
    )

    plan = build_plan(job, 20.0, config)
    keywords = [segment.keyword for segment in plan]

    assert keywords[0] == "opening shot"
    assert "second topic" in keywords
    assert plan[-1].end >= 20.0 - config.video.max_segment


def test_auto_defaulted_title_is_not_used_as_a_search_term(tmp_path, config):
    """A title defaulted from the job name is a slug, not a searchable phrase."""
    config.providers.fallback_keywords = ["usable keyword"]
    job = make_job(tmp_path, name="ep-001")
    assert job.title == "ep-001"

    plan = build_plan(job, 12.0, config)

    assert "ep-001" not in [segment.keyword for segment in plan]


def test_explicit_title_is_used_as_a_last_resort(tmp_path, config):
    config.providers.fallback_keywords = []
    job = make_job(tmp_path, title="Compound Interest Explained")

    plan = build_plan(job, 12.0, config)

    assert "Compound Interest Explained" in [segment.keyword for segment in plan]


def test_keywords_are_preferred_over_fallbacks(tmp_path, config):
    config.providers.fallback_keywords = ["generic filler"]
    job = make_job(tmp_path, keywords=["specific topic"])

    plan = build_plan(job, 8.0, config)

    assert plan[0].keyword == "specific topic"


def test_plan_repeats_rather_than_leaving_a_gap(tmp_path, config):
    """With one keyword and long audio, repeating beats a black tail."""
    config.providers.fallback_keywords = []
    job = make_job(tmp_path, keywords=["only option"])

    plan = build_plan(job, 30.0, config)

    assert plan[-1].end >= 30.0 - config.video.max_segment
    assert len({segment.keyword for segment in plan}) == 1


def test_seed_makes_the_plan_reproducible(tmp_path, config):
    config.providers.fallback_keywords = ["a", "b", "c", "d"]
    job = make_job(tmp_path)

    first = build_plan(job, 20.0, config, rng=random.Random(7))
    second = build_plan(job, 20.0, config, rng=random.Random(7))

    assert [s.to_dict() for s in first] == [s.to_dict() for s in second]


def test_very_short_audio_produces_one_segment(tmp_path, config):
    config.providers.fallback_keywords = ["something"]
    plan = build_plan(make_job(tmp_path), 2.0, config)

    assert len(plan) == 1
    assert plan[0].end == pytest.approx(2.0, abs=0.01)
