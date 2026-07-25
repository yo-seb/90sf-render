"""Small helpers shared across the package. No heavy imports here."""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path

log = logging.getLogger("shortsmith")

_UNSAFE_STEM = re.compile(r"[^A-Za-z0-9._-]+")


def hash_text(text: str, length: int = 12) -> str:
    """Short, stable hash used for cache filenames."""
    digest = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
    return digest[:length]


def safe_stem(text: str, limit: int = 80) -> str:
    """Reduce arbitrary text to a filename stem that cannot escape its directory.

    Path separators, ``..`` and leading dots are all stripped, so untrusted
    input (webhook payloads, queue files) can safely be used to build paths.
    """
    cleaned = _UNSAFE_STEM.sub("-", str(text or ""))
    cleaned = cleaned.replace("..", "-").strip(".-_")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    return cleaned[:limit]


def safe_slug(text: str, limit: int = 45) -> str:
    """Lowercase, hyphen-separated slug — used for stock-asset cache keys."""
    slug = "".join(c.lower() if c.isalnum() else "-" for c in str(text or ""))
    slug = "-".join(part for part in slug.split("-") if part)
    return slug[:limit] or "asset"


def clean_keyword(text: str, limit: int = 80) -> str:
    """Normalise a search term coming from an LLM plan or a queue file."""
    cleaned = str(text or "").strip().replace("#", "").replace("@", "")
    return " ".join(cleaned.split())[:limit]


def download_file(
    url: str,
    path: Path,
    *,
    timeout: int = 90,
    min_bytes: int = 10_000,
    session=None,
) -> bool:
    """Stream ``url`` to ``path``. Returns True if a plausible file landed.

    Existing files larger than ``min_bytes`` are treated as a cache hit and
    left alone. Partial downloads are deleted so a retry starts clean.
    """
    import requests

    if path.exists() and path.stat().st_size > min_bytes:
        return True

    path.parent.mkdir(parents=True, exist_ok=True)
    getter = session.get if session is not None else requests.get
    try:
        with getter(url, stream=True, timeout=timeout) as response:
            response.raise_for_status()
            with open(path, "wb") as handle:
                for chunk in response.iter_content(chunk_size=256 * 1024):
                    if chunk:
                        handle.write(chunk)
    except Exception as exc:  # noqa: BLE001 - network failures are expected, just skip the asset
        log.warning("download failed (%s): %s", url[:70], exc)
        path.unlink(missing_ok=True)
        return False

    if path.exists() and path.stat().st_size > min_bytes:
        return True
    path.unlink(missing_ok=True)
    return False


def configure_logging(verbose: bool = False) -> None:
    """Set up console logging. Called by the CLI, never on import."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
