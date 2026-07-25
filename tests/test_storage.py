"""Storage backends and the completion webhook."""

from __future__ import annotations

import pytest

from shortsmith.notify import post_webhook
from shortsmith.storage import build
from shortsmith.storage.local import LocalStorage


def test_build_returns_local_by_default():
    assert build("local").name == "local"
    assert build("").name == "local"


def test_build_rejects_an_unknown_backend():
    # Unlike a stock provider, silently skipping storage would lose the render.
    with pytest.raises(ValueError, match="unknown storage backend"):
        build("dropbox")


def test_local_upload_copies_into_the_directory(tmp_path):
    source = tmp_path / "render.mp4"
    source.write_bytes(b"video")
    storage = LocalStorage(tmp_path / "out")

    reference = storage.upload(source, "final.mp4")

    assert (tmp_path / "out" / "final.mp4").read_bytes() == b"video"
    assert reference.endswith("final.mp4")


def test_local_upload_sanitises_the_name(tmp_path):
    source = tmp_path / "render.mp4"
    source.write_bytes(b"video")
    storage = LocalStorage(tmp_path / "out")

    storage.upload(source, "../../escaped.mp4")

    assert not (tmp_path.parent / "escaped.mp4").exists()
    assert list((tmp_path / "out").glob("*.mp4"))


def test_local_upload_onto_itself_is_a_no_op(tmp_path):
    directory = tmp_path / "out"
    directory.mkdir()
    target = directory / "final.mp4"
    target.write_bytes(b"video")

    LocalStorage(directory).upload(target, "final.mp4")

    assert target.read_bytes() == b"video"


def test_local_download_copies_out(tmp_path):
    source = tmp_path / "input.mp3"
    source.write_bytes(b"audio")

    result = LocalStorage(tmp_path).download(str(source), tmp_path / "nested" / "copy.mp3")

    assert result.read_bytes() == b"audio"


def test_local_download_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        LocalStorage(tmp_path).download(str(tmp_path / "nope.mp3"), tmp_path / "out.mp3")


# ── webhook ──────────────────────────────────────────────────────────────────
class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self.text = "body"


def test_webhook_reports_success(monkeypatch):
    sent = {}

    def fake_post(url, json, timeout):
        sent["url"] = url
        sent["json"] = json
        return FakeResponse(200)

    monkeypatch.setattr("requests.post", fake_post)

    assert post_webhook("https://example.test/hook", {"status": "done"}) is True
    assert sent["url"] == "https://example.test/hook"
    assert sent["json"] == {"status": "done"}


def test_webhook_reports_a_bad_status(monkeypatch):
    monkeypatch.setattr("requests.post", lambda url, json, timeout: FakeResponse(500))
    assert post_webhook("https://example.test/hook", {}) is False


def test_webhook_never_raises(monkeypatch):
    """A failed notification must not fail a render that already produced a file."""

    def explode(url, json, timeout):
        raise ConnectionError("network down")

    monkeypatch.setattr("requests.post", explode)

    assert post_webhook("https://example.test/hook", {}) is False


def test_webhook_skips_an_empty_url():
    assert post_webhook("", {"status": "done"}) is False
