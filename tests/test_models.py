"""Job parsing, including the legacy key aliases."""

from __future__ import annotations

import json

import pytest

from shortsmith.models import Job, VisualSegment


def test_job_sanitises_its_name(tmp_path):
    job = Job(name="../../escape", audio=tmp_path / "a.mp3")

    assert ".." not in job.name
    assert "/" not in job.name


def test_job_rejects_an_unusable_name(tmp_path):
    with pytest.raises(ValueError, match="alphanumeric"):
        Job(name="///", audio=tmp_path / "a.mp3")


def test_title_defaults_to_the_name(tmp_path):
    assert Job(name="ep-1", audio=tmp_path / "a.mp3").title == "ep-1"


def test_from_dict_reads_the_modern_keys(tmp_path):
    job = Job.from_dict(
        {
            "name": "ep-002",
            "audio": str(tmp_path / "voice.mp3"),
            "title": "Episode Two",
            "description": "body text",
            "tags": ["#a", "#b"],
            "keywords": ["city", "night"],
            "visual_plan": [{"start": 0, "end": 4, "keyword": "skyline"}],
        }
    )

    assert job.name == "ep-002"
    assert job.title == "Episode Two"
    assert job.tags == ["#a", "#b"]
    assert job.keywords == ["city", "night"]
    assert job.visual_plan[0].keyword == "skyline"


def test_from_dict_accepts_legacy_aliases(tmp_path):
    """The original assembler's key names still work, so old queues keep running."""
    job = Job.from_dict(
        {
            "filename": "ep-003",
            "audioFile": str(tmp_path / "voice.mp3"),
            "body": "legacy body",
            "hashtags": ["#money"],
            "search_keywords": "budget, saving",
        }
    )

    assert job.name == "ep-003"
    assert job.description == "legacy body"
    assert job.tags == ["#money"]
    assert job.keywords == ["budget", "saving"]


def test_from_dict_requires_audio():
    with pytest.raises(ValueError, match="audio"):
        Job.from_dict({"name": "x"})


def test_from_json_file(tmp_path):
    path = tmp_path / "job.json"
    path.write_text(
        json.dumps({"name": "ep-004", "audio": "voice.mp3", "title": "Four"}),
        encoding="utf-8",
    )

    assert Job.from_json_file(path).title == "Four"


# ── visual segments ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("key", ["keyword", "search", "query"])
def test_segment_accepts_alternate_keyword_spellings(key):
    segment = VisualSegment.from_dict({"start": 0, "end": 3, key: "sunset"})
    assert segment is not None
    assert segment.keyword == "sunset"


def test_segment_without_a_keyword_is_dropped():
    assert VisualSegment.from_dict({"start": 0, "end": 3}) is None
    assert VisualSegment.from_dict({"keyword": "   "}) is None
    assert VisualSegment.from_dict("not a dict") is None


def test_segment_survives_bad_timings():
    segment = VisualSegment.from_dict({"start": "oops", "end": None, "keyword": "x"})
    assert segment is not None
    assert segment.duration == 0.0


def test_bad_segments_are_skipped_not_fatal(tmp_path):
    job = Job.from_dict(
        {
            "name": "ep",
            "audio": str(tmp_path / "a.mp3"),
            "visual_plan": [
                {"start": 0, "end": 3, "keyword": "good"},
                {"start": 3, "end": 6},
                "garbage",
            ],
        }
    )

    assert [segment.keyword for segment in job.visual_plan] == ["good"]
