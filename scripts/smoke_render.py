"""Render a real video from synthesised inputs, end to end.

The unit suite deliberately avoids moviepy so it stays fast; this covers what
that leaves out — that clips, stills, captions, audio mixing and the ffmpeg
encode still work together. It is what CI runs, and it is the quickest way to
check a local install:

    python scripts/smoke_render.py

Everything is generated, so there are no fixtures in the repo and no network
access is needed.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".smoke"

# Small and short on purpose: this checks that the pipeline runs, not that it
# looks good. A full-size render would take tens of minutes on a CI runner.
WIDTH, HEIGHT, FPS = 360, 640, 12
AUDIO_SECONDS = 6


def ffmpeg() -> str:
    """Path to an ffmpeg binary, preferring one on PATH."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        sys.exit("no ffmpeg found — install it, or `pip install imageio-ffmpeg`")


def build_fixtures(exe: str) -> Path:
    """Synthesise a voiceover, one clip and two stills."""
    media = WORK / "media"
    media.mkdir(parents=True, exist_ok=True)

    run(
        exe,
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=220:duration={AUDIO_SECONDS}",
        "-ac",
        "1",
        "-y",
        str(WORK / "voice.mp3"),
    )
    run(
        exe,
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size={WIDTH}x{HEIGHT}:duration=8:rate={FPS}",
        "-y",
        str(media / "city-skyline-night.mp4"),
    )

    Image.new("RGB", (1200, 1600), (40, 90, 140)).save(media / "ocean-waves.jpg")
    Image.new("RGB", (1400, 1400), (140, 60, 40)).save(media / "desert-road.jpg")

    return media


def run(*args: str) -> None:
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"command failed: {' '.join(args[:3])}...\n{result.stderr[-800:]}")


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK)

    media = build_fixtures(ffmpeg())

    from shortsmith import Config, Job
    from shortsmith.utils import configure_logging
    from shortsmith.video.assemble import build_video

    configure_logging()

    config = Config.load(
        env={},
        overrides={
            "seed": 42,
            "paths": {
                "output_dir": str(WORK / "output"),
                "cache_dir": str(WORK / "cache"),
                "music_dir": str(WORK / "music"),
            },
            "providers": {"order": ["local"], "local_media_dir": str(media)},
            # Keeps CI free of a model download; captions have their own tests.
            "transcription": {"backend": "none"},
            "watermark": {"text": "@smoke"},
            "video": {"width": WIDTH, "height": HEIGHT, "fps": FPS},
        },
    )

    job = Job(
        name="smoke",
        audio=WORK / "voice.mp3",
        title="Smoke Test",
        keywords=["city skyline night", "ocean waves", "desert road"],
    )

    result = build_video(job, config)

    # Verify the output rather than trusting the return value.
    from moviepy.editor import VideoFileClip

    with VideoFileClip(str(result.video)) as clip:
        assert clip.size == [WIDTH, HEIGHT], f"wrong size: {clip.size}"
        assert clip.audio is not None, "render has no audio track"
        assert abs(clip.duration - AUDIO_SECONDS) < 0.5, f"wrong duration: {clip.duration}"

    assert result.sidecar.exists(), "no sidecar written"
    assert result.segments, "no visual segments recorded"

    print(f"\nOK  {result.video}")
    print(
        f"    {clip.size[0]}x{clip.size[1]}, {result.duration:.1f}s, "
        f"{len(result.segments)} segments"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
