"""Pexels provider — free stock video and photos.

Get a key at https://www.pexels.com/api/. The Pexels licence allows
commercial use without attribution, but crediting creators is encouraged; the
candidate's ``credit`` field is written into the render sidecar so you can.
"""

from __future__ import annotations

from typing import Any

import requests

from shortsmith.config import ProvidersConfig
from shortsmith.models import MediaCandidate, MediaKind
from shortsmith.providers import register
from shortsmith.utils import log

VIDEO_SEARCH_URL = "https://api.pexels.com/videos/search"
PHOTO_SEARCH_URL = "https://api.pexels.com/v1/search"


@register("pexels")
class PexelsProvider:
    """Searches Pexels for portrait-orientation clips and stills."""

    name = "pexels"

    def __init__(self, config: ProvidersConfig, session: requests.Session | None = None):
        if not config.pexels_api_key:
            raise ValueError(
                "no Pexels API key. Set providers.pexels_api_key in your config "
                "or the SHORTSMITH_PROVIDERS_PEXELS_API_KEY environment variable."
            )
        self.api_key = config.pexels_api_key
        self.session = session or requests.Session()
        self.session.headers.update({"Authorization": self.api_key})
        self.timeout = 30

    def search(
        self,
        query: str,
        count: int,
        kind: MediaKind | None = None,
    ) -> list[MediaCandidate]:
        candidates: list[MediaCandidate] = []
        if kind in (None, MediaKind.VIDEO):
            candidates.extend(self._videos(query, count))
        if kind in (None, MediaKind.IMAGE):
            candidates.extend(self._photos(query, count))
        return candidates

    # ── internals ────────────────────────────────────────────────────────────
    def _get(self, url: str, query: str, count: int) -> dict[str, Any]:
        response = self.session.get(
            url,
            params={"query": query, "per_page": count, "orientation": "portrait"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()

    def _videos(self, query: str, count: int) -> list[MediaCandidate]:
        try:
            payload = self._get(VIDEO_SEARCH_URL, query, count)
        except Exception as exc:  # noqa: BLE001 - treat as "no results"
            log.warning("pexels video search failed for %r: %s", query, exc)
            return []

        candidates = []
        for video in payload.get("videos") or []:
            best = _best_video_file(video.get("video_files") or [])
            if not best:
                continue
            candidates.append(
                MediaCandidate(
                    kind=MediaKind.VIDEO,
                    url=best["link"],
                    width=int(best.get("width") or 0),
                    height=int(best.get("height") or 0),
                    credit=str(video.get("user", {}).get("name") or "Pexels"),
                )
            )
        return candidates

    def _photos(self, query: str, count: int) -> list[MediaCandidate]:
        try:
            payload = self._get(PHOTO_SEARCH_URL, query, count)
        except Exception as exc:  # noqa: BLE001 - treat as "no results"
            log.warning("pexels photo search failed for %r: %s", query, exc)
            return []

        candidates = []
        for photo in payload.get("photos") or []:
            source = photo.get("src") or {}
            url = (
                source.get("large2x")
                or source.get("portrait")
                or source.get("large")
                or source.get("original")
            )
            if not url:
                continue
            candidates.append(
                MediaCandidate(
                    kind=MediaKind.IMAGE,
                    url=url,
                    width=int(photo.get("width") or 0),
                    height=int(photo.get("height") or 0),
                    credit=str(photo.get("photographer") or "Pexels"),
                )
            )
        return candidates


def _best_video_file(files: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the rendition closest to 1080 wide, preferring taller crops.

    Going much above 1080 wastes bandwidth and decode time for a vertical
    frame; going below it means upscaling.
    """
    usable = [f for f in files if f.get("link")]
    if not usable:
        return None
    return min(
        usable,
        key=lambda f: (abs(int(f.get("width") or 1080) - 1080), -int(f.get("height") or 0)),
    )
