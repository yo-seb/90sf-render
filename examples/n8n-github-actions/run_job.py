"""Render one job from a GitHub Actions `repository_dispatch` payload.

Reads the payload from JOB_PAYLOAD, fetches the voiceover, renders, uploads the
result and posts a callback. Everything after the render is optional — if the
upload or the callback fails, the MP4 still exists as a workflow artifact.

Run locally against the same payload:

    JOB_PAYLOAD="$(cat job.example.json | jq .client_payload)" python run_job.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from shortsmith import Config, Job
from shortsmith.notify import post_webhook
from shortsmith.storage import build as build_storage
from shortsmith.utils import configure_logging, log
from shortsmith.video.assemble import build_video

HERE = Path(__file__).parent
WORK_DIR = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "shortsmith"


def load_payload() -> dict:
    raw = os.environ.get("JOB_PAYLOAD", "").strip()
    if not raw:
        sys.exit("JOB_PAYLOAD is empty — is the workflow passing client_payload?")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        sys.exit(f"JOB_PAYLOAD is not valid JSON: {exc}")
    if not isinstance(payload, dict):
        sys.exit("JOB_PAYLOAD must be a JSON object")
    return payload


def fetch_audio(payload: dict, destination: Path) -> Path:
    """Get the voiceover from Drive or a plain URL, whichever the payload names."""
    destination.parent.mkdir(parents=True, exist_ok=True)

    file_id = str(payload.get("audio_file_id") or payload.get("audioFileId") or "").strip()
    url = str(payload.get("audio_url") or payload.get("audioUrl") or "").strip()

    if file_id:
        log.info("fetching audio from Drive: %s", file_id)
        build_storage("gdrive").download(file_id, destination)
    elif url:
        log.info("fetching audio from URL")
        import requests

        with requests.get(url, stream=True, timeout=180) as response:
            response.raise_for_status()
            with open(destination, "wb") as handle:
                for chunk in response.iter_content(chunk_size=256 * 1024):
                    handle.write(chunk)
    else:
        sys.exit("payload has neither audio_file_id nor audio_url")

    if not destination.exists() or destination.stat().st_size < 1024:
        sys.exit(f"downloaded audio is missing or too small: {destination}")

    log.info("audio ready: %s (%d KB)", destination, destination.stat().st_size // 1024)
    return destination


def main() -> int:
    configure_logging(verbose=True)
    payload = load_payload()

    config = Config.load(HERE / "shortsmith.example.toml")
    # Music and fonts are committed to the repo; everything else is scratch.
    config.paths.music_dir = str(HERE.parents[1] / "music")
    config.paths.output_dir = str(WORK_DIR / "output")
    config.paths.cache_dir = str(WORK_DIR / "cache")

    audio = fetch_audio(payload, WORK_DIR / "audio" / "voice.mp3")
    job = Job.from_dict({**payload, "audio": str(audio)})

    log.info("rendering %s", job.name)
    result = build_video(job, config)

    video_id = str(result.video)
    folder = os.environ.get("SHORTSMITH_GDRIVE_FOLDER_ID", "").strip()
    if folder:
        video_id = build_storage("gdrive").upload(result.video, f"{job.name}.mp4")
    else:
        log.info("no Drive folder configured - leaving the file on the runner")

    callback = os.environ.get("CALLBACK_URL", "").strip()
    if callback:
        post_webhook(
            callback,
            {
                "name": job.name,
                "title": job.title,
                "video_id": video_id,
                "duration": result.duration,
                "status": "done",
            },
        )

    # Surface the path so later workflow steps can pick it up.
    if output_file := os.environ.get("GITHUB_OUTPUT"):
        with open(output_file, "a", encoding="utf-8") as handle:
            handle.write(f"video={result.video}\n")

    log.info("finished: %s", video_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
