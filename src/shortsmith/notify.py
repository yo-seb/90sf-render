"""Post-render notification — tell an automation the file is ready.

Deliberately minimal: one function, one POST. Anything more elaborate belongs
in the orchestrator that called shortsmith, not in the renderer.
"""

from __future__ import annotations

from typing import Any

from shortsmith.utils import log


def post_webhook(url: str, payload: dict[str, Any], timeout: int = 30) -> bool:
    """POST ``payload`` as JSON to ``url``. Returns True on a 2xx response.

    Never raises. A failed notification must not fail a render that already
    produced a file — the caller can retry from the exit code and the sidecar.
    """
    if not url:
        return False

    import requests

    try:
        response = requests.post(url, json=payload, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - notification is best-effort
        log.warning("webhook POST failed: %s", exc)
        return False

    if response.ok:
        log.info("webhook notified (%s)", response.status_code)
        return True

    log.warning("webhook returned %s: %s", response.status_code, response.text[:200])
    return False
