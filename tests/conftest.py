"""Shared fixtures.

Nothing here needs moviepy, ffmpeg or a speech model — the whole suite runs
on a plain ``pip install -e '.[dev]'``.
"""

from __future__ import annotations

import pytest

from shortsmith.config import Config


@pytest.fixture(autouse=True)
def _isolated_cwd(tmp_path, monkeypatch):
    """Run every test in an empty directory.

    ``Config.load()`` with no path auto-discovers ``shortsmith.toml`` from the
    working directory. Without this, a developer's own config file at the repo
    root would silently change what the tests are asserting against.
    """
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def config(tmp_path) -> Config:
    """A Config with deterministic seeding and paths under tmp_path."""
    return Config.load(
        env={},
        overrides={
            "seed": 1234,
            "paths": {
                "work_dir": str(tmp_path),
                "output_dir": str(tmp_path / "output"),
                "cache_dir": str(tmp_path / "cache"),
                "music_dir": str(tmp_path / "music"),
                "fonts_dir": str(tmp_path / "fonts"),
            },
        },
    )


@pytest.fixture
def words():
    """Word timings shaped like a transcription backend returns them."""

    def build(text: str, per_word: float = 0.3, start: float = 0.0):
        items = []
        cursor = start
        for token in text.split():
            items.append({"word": token, "start": cursor, "end": cursor + per_word})
            cursor += per_word
        return items

    return build
