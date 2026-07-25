"""Asset resolution: no repeats inside a video, cache reuse, graceful failure."""

from __future__ import annotations

from shortsmith.assets import AssetResolver, local_path_from_uri
from shortsmith.models import MediaCandidate, MediaKind
from shortsmith.providers.local import LocalProvider


class FakeProvider:
    """Returns local file:// candidates without touching the network."""

    name = "fake"

    def __init__(self, files):
        self.files = files
        self.queries = []

    def search(self, query, count, kind=None):
        self.queries.append(query)
        return [
            MediaCandidate(
                kind=MediaKind.VIDEO if path.suffix == ".mp4" else MediaKind.IMAGE,
                url=path.resolve().as_uri(),
                credit=path.stem,
            )
            for path in self.files
        ][:count]


class BrokenProvider:
    name = "broken"

    def search(self, query, count, kind=None):
        raise RuntimeError("provider exploded")


def make_media(tmp_path, names):
    directory = tmp_path / "media"
    directory.mkdir(exist_ok=True)
    paths = []
    for name in names:
        path = directory / name
        # Large enough to clear the download size sanity check.
        path.write_bytes(b"\0" * 20_000)
        paths.append(path)
    return paths


def test_file_uri_round_trips_to_the_same_path(tmp_path):
    """Regression: the URI -> path conversion must work on POSIX and Windows.

    Stripping the leading slash makes Windows' ``/C:/x`` correct but silently
    turns POSIX' ``/tmp/x`` into a relative path that resolves to nothing.
    """
    original = (tmp_path / "clip.mp4").resolve()
    original.write_bytes(b"\0")

    recovered = local_path_from_uri(original.as_uri())

    assert recovered == original
    assert recovered.is_absolute()
    assert recovered.exists()


def test_file_uri_round_trips_with_awkward_characters(tmp_path):
    """Percent-decoding has to happen too — stock filenames contain spaces."""
    directory = tmp_path / "my media"
    directory.mkdir()
    original = (directory / "city skyline #1.mp4").resolve()
    original.write_bytes(b"\0")

    assert local_path_from_uri(original.as_uri()) == original


def test_resolves_a_candidate_to_a_local_file(tmp_path, config):
    files = make_media(tmp_path, ["a.mp4"])
    resolver = AssetResolver([FakeProvider(files)], config, tmp_path / "cache")

    asset = resolver.resolve("skyline")

    assert asset is not None
    assert asset.path.exists()
    assert asset.kind is MediaKind.VIDEO


def test_never_reuses_an_asset_within_one_video(tmp_path, config):
    files = make_media(tmp_path, ["a.mp4", "b.mp4", "c.mp4"])
    resolver = AssetResolver([FakeProvider(files)], config, tmp_path / "cache")

    resolved = [resolver.resolve(f"query {i}") for i in range(3)]
    paths = [asset.path for asset in resolved if asset is not None]

    assert len(paths) == 3
    assert len(set(paths)) == 3


def test_returns_none_when_the_pool_is_exhausted(tmp_path, config):
    files = make_media(tmp_path, ["only.mp4"])
    resolver = AssetResolver([FakeProvider(files)], config, tmp_path / "cache")

    assert resolver.resolve("first") is not None
    assert resolver.resolve("second") is None


def test_a_fresh_resolver_may_reuse_cached_files(tmp_path, config):
    """The no-repeat rule is per video, not global — caching is the point."""
    files = make_media(tmp_path, ["only.mp4"])
    cache = tmp_path / "cache"

    first = AssetResolver([FakeProvider(files)], config, cache).resolve("skyline")
    second = AssetResolver([], config, cache).resolve("skyline")

    assert first is not None
    assert second is not None
    assert second.source == "cache"
    assert second.path == first.path


def test_the_same_url_is_one_cached_file_across_keywords(tmp_path, config):
    """Two keywords returning the same stock clip must not yield two copies.

    Keying the cache by keyword instead of by source URL would store the file
    twice and let the identical shot appear twice in one video.
    """
    files = make_media(tmp_path, ["shared.mp4"])
    resolver = AssetResolver([FakeProvider(files)], config, tmp_path / "cache")

    first = resolver.resolve("city at night")
    resolver.used.clear()  # simulate a different video reusing the cache
    second = resolver.resolve("urban skyline")

    assert first is not None
    assert second is not None
    assert first.path == second.path
    assert len(list((tmp_path / "cache" / "video").glob("*.mp4"))) == 1


def test_the_keyword_index_survives_a_new_resolver(tmp_path, config):
    files = make_media(tmp_path, ["a.mp4"])
    cache = tmp_path / "cache"

    AssetResolver([FakeProvider(files)], config, cache).resolve("skyline")
    reloaded = AssetResolver([], config, cache)

    assert reloaded.index
    assert reloaded.resolve("skyline") is not None


def test_attribution_survives_a_cache_hit(tmp_path, config):
    """Stock credits must not evaporate once the cache is warm."""
    files = make_media(tmp_path, ["a.mp4"])
    cache = tmp_path / "cache"

    fresh = AssetResolver([FakeProvider(files)], config, cache).resolve("skyline")
    cached = AssetResolver([], config, cache).resolve("skyline")

    assert fresh is not None and fresh.credit == "a"
    assert cached is not None and cached.source == "cache"
    assert cached.credit == "a"


def test_a_corrupt_index_is_recovered_from(tmp_path, config):
    cache = tmp_path / "cache"
    cache.mkdir(parents=True)
    (cache / "index.json").write_text("{not json", encoding="utf-8")

    files = make_media(tmp_path, ["a.mp4"])
    resolver = AssetResolver([FakeProvider(files)], config, cache)

    assert resolver.index == {}
    assert resolver.resolve("skyline") is not None


def test_a_failing_provider_does_not_break_resolution(tmp_path, config):
    files = make_media(tmp_path, ["a.mp4"])
    resolver = AssetResolver([BrokenProvider(), FakeProvider(files)], config, tmp_path / "cache")

    assert resolver.resolve("skyline") is not None


def test_no_providers_yields_no_asset(tmp_path, config):
    assert AssetResolver([], config, tmp_path / "cache").resolve("skyline") is None


def test_preference_puts_the_wanted_kind_first(tmp_path, config):
    files = make_media(tmp_path, ["a.mp4", "b.jpg"])
    resolver = AssetResolver([FakeProvider(files)], config, tmp_path / "cache")

    asset = resolver.resolve("skyline", prefer=MediaKind.IMAGE)

    assert asset is not None
    assert asset.kind is MediaKind.IMAGE


# ── local provider ───────────────────────────────────────────────────────────
def test_local_provider_matches_on_filename(tmp_path, config):
    make_media(tmp_path, ["city-skyline-night.mp4", "desert-road.jpg"])
    config.providers.local_media_dir = str(tmp_path / "media")
    provider = LocalProvider(config.providers)

    results = provider.search("city skyline", 5)

    assert len(results) == 1
    assert "city-skyline-night" in results[0].url


def test_local_provider_returns_nothing_for_a_miss(tmp_path, config):
    make_media(tmp_path, ["city-skyline.mp4"])
    config.providers.local_media_dir = str(tmp_path / "media")

    assert LocalProvider(config.providers).search("underwater volcano", 5) == []


def test_local_provider_wildcard_folder_matches_anything(tmp_path, config):
    directory = tmp_path / "media" / "_any"
    directory.mkdir(parents=True)
    (directory / "filler.mp4").write_bytes(b"\0" * 20_000)
    config.providers.local_media_dir = str(tmp_path / "media")

    assert LocalProvider(config.providers).search("totally unrelated", 5)


def test_local_provider_needs_a_real_directory(tmp_path, config):
    config.providers.local_media_dir = str(tmp_path / "missing")

    try:
        LocalProvider(config.providers)
    except ValueError as exc:
        assert "does not exist" in str(exc)
    else:
        raise AssertionError("expected a ValueError")
