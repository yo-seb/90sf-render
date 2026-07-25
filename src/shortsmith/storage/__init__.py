"""Storage backends for finished renders and remote inputs.

The default is :class:`~shortsmith.storage.local.LocalStorage`, which just
leaves files on disk. Other backends are opt-in and only imported when named,
so nobody installs Google API clients to render to a local folder.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class Storage(Protocol):
    """Somewhere renders are published to and inputs are fetched from."""

    name: str

    def upload(self, path: Path, name: str) -> str:
        """Publish ``path`` under ``name``. Returns a backend-specific reference."""
        ...

    def download(self, reference: str, destination: Path) -> Path:
        """Fetch ``reference`` to ``destination``. Returns the local path."""
        ...


def build(name: str, **options) -> Storage:
    """Instantiate a storage backend by name.

    Known names: ``local``, ``gdrive``. Unknown names raise, because unlike a
    dead stock provider, silently dropping the upload step would lose work.
    """
    key = (name or "local").strip().lower()

    if key == "local":
        from shortsmith.storage.local import LocalStorage

        return LocalStorage(**options)

    if key in ("gdrive", "google-drive", "googledrive"):
        from shortsmith.storage.gdrive import GoogleDriveStorage

        return GoogleDriveStorage(**options)

    raise ValueError(f"unknown storage backend {name!r} (expected 'local' or 'gdrive')")


__all__ = ["Storage", "build"]
