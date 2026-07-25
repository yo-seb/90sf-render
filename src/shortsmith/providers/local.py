"""Local provider — serve B-roll from a folder on disk.

Useful for three things: rendering with no API key at all, reusing footage you
have already licensed, and getting deterministic output in tests.

Matching is by filename. A file called ``city-skyline-night.mp4`` matches the
query "city skyline", so organising a folder is as simple as naming things
sensibly. Files under a ``_any/`` subfolder match every query, which gives you
a generic-filler pool.
"""

from __future__ import annotations

from pathlib import Path

from shortsmith.config import ProvidersConfig
from shortsmith.models import MediaCandidate, MediaKind
from shortsmith.providers import register

VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

#: Files in a folder with this name are candidates for any query.
WILDCARD_DIR = "_any"


@register("local")
class LocalProvider:
    """Scans a directory tree for media whose filename matches the query."""

    name = "local"

    def __init__(self, config: ProvidersConfig):
        if not config.local_media_dir:
            raise ValueError(
                "no local media directory. Set providers.local_media_dir to a "
                "folder of clips/stills, or drop 'local' from providers.order."
            )
        self.root = Path(config.local_media_dir).expanduser()
        if not self.root.is_dir():
            raise ValueError(f"local media directory does not exist: {self.root}")

    def search(
        self,
        query: str,
        count: int,
        kind: MediaKind | None = None,
    ) -> list[MediaCandidate]:
        tokens = [token for token in query.lower().split() if len(token) > 2]
        scored: list[tuple[int, MediaCandidate]] = []

        for path in sorted(self.root.rglob("*")):
            if not path.is_file():
                continue
            file_kind = _kind_of(path)
            if file_kind is None or (kind is not None and file_kind is not kind):
                continue

            score = _score(path, tokens, self.root)
            if score > 0:
                scored.append((score, _candidate(path, file_kind)))

        scored.sort(key=lambda item: -item[0])
        return [candidate for _score_value, candidate in scored[:count]]


def _kind_of(path: Path) -> MediaKind | None:
    suffix = path.suffix.lower()
    if suffix in VIDEO_SUFFIXES:
        return MediaKind.VIDEO
    if suffix in IMAGE_SUFFIXES:
        return MediaKind.IMAGE
    return None


def _score(path: Path, tokens: list[str], root: Path) -> int:
    """Higher is better. Zero means "not a match"."""
    if WILDCARD_DIR in path.relative_to(root).parts:
        return 1  # always eligible, but ranked below any real keyword match
    if not tokens:
        return 0
    haystack = str(path.relative_to(root)).lower().replace("_", "-").replace("/", "-")
    return 10 * sum(1 for token in tokens if token in haystack)


def _candidate(path: Path, kind: MediaKind) -> MediaCandidate:
    return MediaCandidate(
        kind=kind,
        url=path.resolve().as_uri(),
        credit=f"local:{path.name}",
    )
