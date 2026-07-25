"""Stock-footage providers.

A provider turns a search term into downloadable candidates. Implement
:class:`StockProvider` and register it to add a new source::

    from shortsmith.providers import register

    @register("pixabay")
    class PixabayProvider:
        def __init__(self, config): ...
        def search(self, query, count, kind=None): ...
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, runtime_checkable

from shortsmith.config import ProvidersConfig
from shortsmith.models import MediaCandidate, MediaKind


@runtime_checkable
class StockProvider(Protocol):
    """Source of stock clips and stills for a search term."""

    name: str

    def search(
        self,
        query: str,
        count: int,
        kind: MediaKind | None = None,
    ) -> list[MediaCandidate]:
        """Return up to ``count`` candidates for ``query``.

        ``kind`` narrows the search to video or images; ``None`` means both.
        Implementations should return an empty list on failure rather than
        raising, so one dead provider does not abort a render.
        """
        ...


_REGISTRY: dict[str, Callable[[ProvidersConfig], StockProvider]] = {}


def register(name: str) -> Callable[[type], type]:
    """Class decorator registering a provider under ``name``."""

    def decorator(cls: type) -> type:
        cls.name = name  # type: ignore[attr-defined]
        _REGISTRY[name] = cls  # type: ignore[assignment]
        return cls

    return decorator


def available() -> list[str]:
    """Names of every registered provider."""
    return sorted(_REGISTRY)


def build(names: list[str], config: ProvidersConfig) -> list[StockProvider]:
    """Instantiate the named providers, skipping any that cannot configure.

    A provider that raises during construction (missing API key, missing
    directory) is logged and dropped rather than killing the render.
    """
    # Import for side effects: each module registers itself.
    from shortsmith.providers import local, pexels  # noqa: F401
    from shortsmith.utils import log

    providers: list[StockProvider] = []
    for name in names:
        factory = _REGISTRY.get(name)
        if factory is None:
            log.warning("unknown stock provider %r (available: %s)", name, ", ".join(available()))
            continue
        try:
            providers.append(factory(config))
        except Exception as exc:  # noqa: BLE001 - a provider that won't start is just skipped
            log.warning("stock provider %r unavailable: %s", name, exc)
    return providers


__all__ = ["MediaCandidate", "MediaKind", "StockProvider", "available", "build", "register"]
