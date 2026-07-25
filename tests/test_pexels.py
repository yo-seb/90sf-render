"""Pexels provider — parsing and rendition choice, with no network access."""

from __future__ import annotations

import pytest

from shortsmith.models import MediaKind
from shortsmith.providers.pexels import PexelsProvider, _best_video_file


class FakeSession:
    """Stands in for requests.Session, returning canned payloads per URL."""

    def __init__(self, payloads=None, error=None):
        self.payloads = payloads or {}
        self.error = error
        self.headers = {}
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if self.error:
            raise self.error
        return FakeResponse(self.payloads.get("videos" if "videos" in url else "photos", {}))


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def make_provider(config, **kwargs):
    config.providers.pexels_api_key = "test-key"
    return PexelsProvider(config.providers, session=FakeSession(**kwargs))


# ── rendition choice ─────────────────────────────────────────────────────────
def test_picks_the_rendition_closest_to_1080_wide():
    best = _best_video_file(
        [
            {"link": "a", "width": 640, "height": 1138},
            {"link": "b", "width": 1080, "height": 1920},
            {"link": "c", "width": 3840, "height": 2160},
        ]
    )
    assert best["link"] == "b"


def test_prefers_the_taller_crop_at_equal_width():
    best = _best_video_file(
        [
            {"link": "short", "width": 1080, "height": 1080},
            {"link": "tall", "width": 1080, "height": 1920},
        ]
    )
    assert best["link"] == "tall"


def test_ignores_renditions_without_a_link():
    assert _best_video_file([{"width": 1080}]) is None
    assert _best_video_file([]) is None


# ── construction ─────────────────────────────────────────────────────────────
def test_requires_an_api_key(config):
    config.providers.pexels_api_key = ""
    with pytest.raises(ValueError, match="Pexels API key"):
        PexelsProvider(config.providers)


def test_sends_the_key_as_an_auth_header(config):
    provider = make_provider(config)
    assert provider.session.headers["Authorization"] == "test-key"


# ── searching ────────────────────────────────────────────────────────────────
def test_parses_videos_and_photos(config):
    provider = make_provider(
        config,
        payloads={
            "videos": {
                "videos": [
                    {
                        "video_files": [{"link": "https://v/1.mp4", "width": 1080, "height": 1920}],
                        "user": {"name": "Alex"},
                    }
                ]
            },
            "photos": {
                "photos": [
                    {
                        "src": {"large2x": "https://p/1.jpg"},
                        "photographer": "Sam",
                        "width": 1080,
                        "height": 1920,
                    }
                ]
            },
        },
    )

    results = provider.search("city", 5)

    kinds = {candidate.kind for candidate in results}
    assert kinds == {MediaKind.VIDEO, MediaKind.IMAGE}
    assert {candidate.credit for candidate in results} == {"Alex", "Sam"}


def test_kind_filter_limits_the_requests(config):
    provider = make_provider(config, payloads={"videos": {"videos": []}})

    provider.search("city", 5, kind=MediaKind.VIDEO)

    assert len(provider.session.calls) == 1
    assert "videos" in provider.session.calls[0][0]


def test_requests_portrait_orientation(config):
    provider = make_provider(config)
    provider.search("city", 7)

    _url, params = provider.session.calls[0]
    assert params["orientation"] == "portrait"
    assert params["per_page"] == 7


def test_a_network_error_yields_no_results_rather_than_raising(config):
    """One failing search must not abort a render."""
    provider = make_provider(config, error=ConnectionError("boom"))

    assert provider.search("city", 5) == []


def test_malformed_payloads_are_survived(config):
    provider = make_provider(
        config,
        payloads={
            "videos": {"videos": [{"video_files": []}, {}]},
            "photos": {"photos": [{"src": {}}, {}]},
        },
    )

    assert provider.search("city", 5) == []
