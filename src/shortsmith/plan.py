"""Build the visual plan: which search term is on screen, and when.

A plan is a list of :class:`~shortsmith.models.VisualSegment`. Callers can
supply one (an LLM writing beats alongside a script, say) or let this module
derive one from the job's keywords. Either way the plan is normalised to cover
the full audio duration with segments inside the configured length range.
"""

from __future__ import annotations

import random

from shortsmith.config import Config
from shortsmith.models import Job, VisualSegment
from shortsmith.utils import clean_keyword

#: A segment shorter than this is not worth a cut.
MIN_USABLE_SEGMENT = 1.0


def build_plan(
    job: Job,
    duration: float,
    config: Config,
    *,
    rng: random.Random | None = None,
) -> list[VisualSegment]:
    """Return a plan covering ``duration`` seconds.

    The job's own plan is used first, retimed to sit back-to-back. If it runs
    short, it is extended with the job's keywords and then the configured
    fallback keywords. Keywords repeat only once every other option is
    exhausted, so a long video does not loop the same shot every 4 seconds.
    """
    rng = rng or random.Random(config.seed)
    video = config.video

    segments: list[VisualSegment] = []
    cursor = 0.0
    used: set[str] = set()

    for segment in job.visual_plan:
        if cursor >= duration - 0.2:
            break
        length = _clamp(segment.duration or _random_length(video, rng), video)
        end = min(duration, cursor + length)
        if end - cursor < MIN_USABLE_SEGMENT:
            break
        segments.append(VisualSegment(round(cursor, 2), round(end, 2), segment.keyword))
        used.add(segment.keyword.lower())
        cursor = end

    if cursor < duration - 0.2:
        filler = _filler_keywords(job, config, used)
        cursor = _extend(segments, filler, cursor, duration, video, rng)

    # Last resort: nothing to search for at all. Repeat what we have so the
    # tail is not a black screen.
    if cursor < duration - 0.2:
        repeats = [segment.keyword for segment in segments] or ["background"]
        _extend(segments, repeats, cursor, duration, video, rng, allow_repeat=True)

    return segments


def _extend(
    segments: list[VisualSegment],
    keywords: list[str],
    cursor: float,
    duration: float,
    video,
    rng: random.Random,
    *,
    allow_repeat: bool = False,
) -> float:
    """Append segments from ``keywords`` until ``duration`` is covered."""
    index = 0
    while cursor < duration - 0.2 and keywords:
        if index >= len(keywords) and not allow_repeat:
            break
        keyword = keywords[index % len(keywords)]
        index += 1

        length = _clamp(_random_length(video, rng), video)
        end = min(duration, cursor + length)
        if end - cursor < MIN_USABLE_SEGMENT:
            break
        segments.append(VisualSegment(round(cursor, 2), round(end, 2), keyword))
        cursor = end
    return cursor


def _filler_keywords(job: Job, config: Config, used: set[str]) -> list[str]:
    """Explicit job keywords first, then the configured fallbacks, then the title.

    The title is a poor search term ("How I Saved $4,000" matches nothing in a
    stock library), so it is a last resort — and it is skipped entirely when it
    was auto-defaulted from the job name, which would search for a slug.
    """
    ordered: list[str] = []
    seen = set(used)

    title_usable = job.title and job.title != job.name
    sources = [
        job.keywords,
        config.providers.fallback_keywords,
        [job.title] if title_usable else [],
    ]
    for source in sources:
        for raw in source:
            keyword = clean_keyword(raw)
            if keyword and keyword.lower() not in seen:
                ordered.append(keyword)
                seen.add(keyword.lower())
    return ordered


def _random_length(video, rng: random.Random) -> float:
    return rng.uniform(video.min_segment, video.max_segment)


def _clamp(length: float, video) -> float:
    return max(video.min_segment, min(video.max_segment, length))
