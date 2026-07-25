"""Local filesystem storage — the default, and the one that needs no setup."""

from __future__ import annotations

import shutil
from pathlib import Path

from shortsmith.utils import log, safe_stem


class LocalStorage:
    """Copies renders into a directory. ``upload`` returns the absolute path."""

    name = "local"

    def __init__(self, directory: Path | str = "./output"):
        self.directory = Path(directory).expanduser()

    def upload(self, path: Path, name: str) -> str:
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / _safe_name(name)
        if Path(path).resolve() != target.resolve():
            shutil.copy2(path, target)
        log.info("stored %s", target)
        return str(target.resolve())

    def download(self, reference: str, destination: Path) -> Path:
        source = Path(reference).expanduser()
        if not source.exists():
            raise FileNotFoundError(f"no such file: {source}")
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if source.resolve() != destination.resolve():
            shutil.copy2(source, destination)
        return destination


def _safe_name(name: str) -> str:
    """Keep the extension, sanitise the stem so it cannot escape the directory."""
    candidate = Path(name)
    stem = safe_stem(candidate.stem) or "render"
    suffix = candidate.suffix if candidate.suffix.isascii() else ""
    return f"{stem}{suffix}"
