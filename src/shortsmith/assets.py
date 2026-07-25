"""Resolve plan keywords into local media files.

Sits between the providers and the render layer, and owns three things the
providers should not care about: an on-disk cache, the rule that no asset is
reused inside a single video, and the alternating video/still rhythm.

Cached files are named after a hash of their **source URL**, not the keyword
that found them. Two keywords ("city at night", "urban skyline") routinely
return the same stock clip; keying by keyword would store it twice under two
names and let it appear twice in one video, which is the most obvious tell of
an automated edit. A small JSON index maps keywords back to the files they
found, so keyword lookup still hits the cache.
"""

from __future__ import annotations

import json
import random
import shutil
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

from shortsmith.config import Config
from shortsmith.models import MediaAsset, MediaCandidate, MediaKind
from shortsmith.providers import StockProvider
from shortsmith.utils import download_file, hash_text, log, safe_slug

INDEX_FILENAME = "index.json"
INDEX_VERSION = 1


class AssetResolver:
    """Finds one unused local file per keyword, caching downloads between runs.

    ``used`` is per-resolver, so construct one per video: repeating a shot
    inside a short is the single most obvious tell of an automated edit.
    """

    def __init__(
        self,
        providers: list[StockProvider],
        config: Config,
        cache_dir: Path,
        *,
        rng: random.Random | None = None,
    ):
        self.providers = providers
        self.config = config
        self.cache_dir = Path(cache_dir)
        self.video_dir = self.cache_dir / "video"
        self.image_dir = self.cache_dir / "image"
        for directory in (self.video_dir, self.image_dir):
            directory.mkdir(parents=True, exist_ok=True)
        self.rng = rng or random.Random(config.seed)
        self.used: set[str] = set()
        self.index_path = self.cache_dir / INDEX_FILENAME
        self.index, self.credits = self._load_index()

    def resolve(self, keyword: str, prefer: MediaKind = MediaKind.VIDEO) -> MediaAsset | None:
        """Return an unused local asset for ``keyword``, or None if none can be had."""
        cached = self._from_cache(keyword)
        if cached is not None:
            return cached

        candidates = self._search(keyword)
        if not candidates:
            log.info("no stock results for %r", keyword)
            return None

        for candidate in self._rank(candidates, prefer):
            asset = self._materialise(candidate, keyword)
            if asset is not None:
                return asset
        return None

    # ── search + ranking ─────────────────────────────────────────────────────
    def _search(self, keyword: str) -> list[MediaCandidate]:
        count = self.config.providers.results_per_query
        results: list[MediaCandidate] = []
        for provider in self.providers:
            try:
                results.extend(provider.search(keyword, count))
            except Exception as exc:  # noqa: BLE001 - one bad provider must not stop the render
                log.warning("provider %s failed on %r: %s", provider.name, keyword, exc)
            if results:
                # First provider with results wins; order expresses preference.
                break
        return results

    def _rank(self, candidates: list[MediaCandidate], prefer: MediaKind) -> list[MediaCandidate]:
        """Preferred kind first, with the top few shuffled.

        Shuffling only the head keeps quality high (stock APIs return their
        best matches first) while stopping repeated renders of the same script
        from picking identical footage every time.
        """
        ordered = sorted(candidates, key=lambda c: 0 if c.kind is prefer else 1)
        head, tail = ordered[:4], ordered[4:]
        self.rng.shuffle(head)
        return head + tail

    # ── cache + download ─────────────────────────────────────────────────────
    def _from_cache(self, keyword: str) -> MediaAsset | None:
        """Return a previously downloaded asset this keyword has found before."""
        names = list(self.index.get(safe_slug(keyword), []))
        self.rng.shuffle(names)

        for name in names:
            for directory, kind in (
                (self.video_dir, MediaKind.VIDEO),
                (self.image_dir, MediaKind.IMAGE),
            ):
                path = directory / name
                if path.is_file() and self._claim(path):
                    return MediaAsset(
                        kind=kind,
                        path=path,
                        query=keyword,
                        source="cache",
                        # Attribution has to survive a cache hit, or the credits
                        # list silently empties out as the cache warms up.
                        credit=self.credits.get(name, ""),
                    )
        return None

    def _materialise(self, candidate: MediaCandidate, keyword: str) -> MediaAsset | None:
        """Get ``candidate`` onto disk — copied for file:// URLs, downloaded otherwise."""
        directory = self.video_dir if candidate.kind is MediaKind.VIDEO else self.image_dir
        # Named by source URL, so the same asset is one file no matter which
        # keyword surfaced it — that is what makes the no-repeat rule hold.
        path = directory / f"{hash_text(candidate.url, 16)}{_suffix_for(candidate)}"

        if not self._claim(path):
            return None

        if candidate.url.startswith("file://"):
            source = local_path_from_uri(candidate.url)
            if not source.exists():
                self.used.discard(str(path))
                return None
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, path)
        elif not download_file(candidate.url, path):
            self.used.discard(str(path))
            return None

        self._remember(keyword, path.name, candidate.credit)
        return MediaAsset(
            kind=candidate.kind,
            path=path,
            query=keyword,
            source="stock",
            credit=candidate.credit,
        )

    def _claim(self, path: Path) -> bool:
        """Reserve ``path`` for this video. False if it is already spoken for."""
        key = str(path.resolve() if path.exists() else path)
        if key in self.used:
            return False
        self.used.add(key)
        return True

    # ── keyword index ────────────────────────────────────────────────────────
    def _load_index(self) -> tuple[dict[str, list[str]], dict[str, str]]:
        """Read the cache index as ``(keywords, credits)``.

        Tolerates a missing, corrupt or older file: the index is a convenience,
        never a source of truth, so anything unreadable is discarded and
        rebuilt as the cache is used again.
        """
        empty: tuple[dict[str, list[str]], dict[str, str]] = ({}, {})
        if not self.index_path.exists():
            return empty

        try:
            loaded = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("asset cache index unreadable, starting fresh: %s", exc)
            return empty

        if not isinstance(loaded, dict):
            return empty

        keywords = loaded.get("keywords")
        if not isinstance(keywords, dict):
            return empty

        credits = loaded.get("credits")
        return (
            {slug: list(names) for slug, names in keywords.items() if isinstance(names, list)},
            credits if isinstance(credits, dict) else {},
        )

    def _remember(self, keyword: str, filename: str, credit: str = "") -> None:
        """Record that ``keyword`` found ``filename``, so later runs hit the cache."""
        names = self.index.setdefault(safe_slug(keyword), [])
        if filename not in names:
            names.append(filename)
        if credit:
            self.credits[filename] = credit

        payload = {"version": INDEX_VERSION, "keywords": self.index, "credits": self.credits}
        try:
            self.index_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError as exc:  # a read-only cache dir must not fail the render
            log.warning("could not update asset cache index: %s", exc)


def local_path_from_uri(uri: str) -> Path:
    """Convert a ``file://`` URI back to a local path, on any platform.

    Hand-rolling this is a trap. ``urlparse("file:///tmp/a.mp4").path`` gives
    ``/tmp/a.mp4``, which is already correct on POSIX, but the Windows form
    ``file:///C:/a.mp4`` gives ``/C:/a.mp4`` and needs the leading slash
    dropped. Stripping it unconditionally turns every POSIX absolute path into
    a relative one. ``url2pathname`` is platform-aware and also handles the
    percent-decoding, so paths with spaces survive the round trip.
    """
    return Path(url2pathname(urlparse(uri).path))


def _suffix_for(candidate: MediaCandidate) -> str:
    """File extension for a candidate, from its URL where possible."""
    parsed = Path(urlparse(candidate.url).path)
    suffix = parsed.suffix.lower()
    if candidate.kind is MediaKind.VIDEO:
        return suffix if suffix in (".mp4", ".mov", ".m4v", ".webm") else ".mp4"
    return suffix if suffix in (".jpg", ".jpeg", ".png", ".webp") else ".jpg"
