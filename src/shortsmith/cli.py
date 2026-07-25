"""Command line interface.

shortsmith render job.json
shortsmith render --audio voice.mp3 --name ep-001 --keywords "city,night"
shortsmith captions "SAVED $4,000 IN A MONTH" --out preview.png
shortsmith init
shortsmith doctor
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from shortsmith import __version__
from shortsmith.config import Config
from shortsmith.models import Job
from shortsmith.utils import configure_logging, log

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return EXIT_USAGE

    configure_logging(verbose=getattr(args, "verbose", False))

    handlers = {
        "render": _cmd_render,
        "captions": _cmd_captions,
        "init": _cmd_init,
        "doctor": _cmd_doctor,
    }
    try:
        return handlers[args.command](args)
    except KeyboardInterrupt:
        log.warning("interrupted")
        return EXIT_ERROR
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        # Expected, actionable failures: show the message, not a traceback.
        log.error("%s", exc)
        return EXIT_ERROR


# ── commands ─────────────────────────────────────────────────────────────────
def _cmd_render(args) -> int:
    config = _load_config(args)
    job = _load_job(args)

    from shortsmith.video.assemble import build_video

    result = build_video(job, config)

    if args.upload:
        from shortsmith.storage import build as build_storage

        storage = build_storage(args.upload)
        reference = storage.upload(result.video, result.video.name)
        print(f"uploaded: {reference}")

    if args.webhook:
        from shortsmith.notify import post_webhook

        post_webhook(
            args.webhook,
            {
                "name": job.name,
                "title": job.title,
                "video": str(result.video),
                "duration": result.duration,
                "status": "done",
            },
        )

    print(result.video)
    return EXIT_OK


def _cmd_captions(args) -> int:
    """Render one caption image — a fast way to tune styling without encoding."""
    from shortsmith.captions.render import CaptionRenderer

    config = _load_config(args)
    renderer = CaptionRenderer(config.captions, config.video.size, Path(args.out).parent or Path())
    rendered = renderer.render(args.text)

    destination = Path(args.out)
    if rendered.resolve() != destination.resolve():
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(rendered.read_bytes())

    print(destination)
    return EXIT_OK


def _cmd_init(args) -> int:
    """Write a starter config file next to a workdir skeleton."""
    target = Path(args.path)
    if target.exists() and not args.force:
        log.error("%s already exists (use --force to overwrite)", target)
        return EXIT_ERROR

    target.write_text(_STARTER_CONFIG, encoding="utf-8")
    for directory in ("workdir/output", "workdir/cache", "workdir/music", "workdir/media"):
        Path(directory).mkdir(parents=True, exist_ok=True)

    print(f"wrote {target}")
    print("next: put a voiceover somewhere, then run")
    print("  shortsmith render --audio voice.mp3 --name my-first-short")
    return EXIT_OK


def _cmd_doctor(args) -> int:
    """Report which optional pieces are installed and which are missing."""
    config = _load_config(args)
    checks = [
        ("moviepy (rendering)", _module_ok("moviepy.editor"), "pip install 'shortsmith[render]'"),
        ("ffmpeg binary", _ffmpeg_ok(), "install ffmpeg, or pip install imageio-ffmpeg"),
        (
            "faster-whisper (captions)",
            _module_ok("faster_whisper"),
            "pip install 'shortsmith[faster-whisper]'",
        ),
        ("whisper (captions, alt)", _module_ok("whisper"), "pip install 'shortsmith[whisper]'"),
        (
            "google-api-python-client (Drive)",
            _module_ok("googleapiclient"),
            "pip install 'shortsmith[gdrive]'",
        ),
        ("pyyaml (YAML config)", _module_ok("yaml"), "pip install 'shortsmith[yaml]'"),
    ]

    print(f"shortsmith {__version__}\n")
    for label, ok, hint in checks:
        print(f"  {'OK  ' if ok else 'MISS'}  {label}{'' if ok else f'   -> {hint}'}")

    print("\nconfig:")
    print(f"  providers   {', '.join(config.providers.order) or '(none)'}")
    print(f"  pexels key  {'set' if config.providers.pexels_api_key else 'not set'}")
    print(f"  transcribe  {config.transcription.backend} / {config.transcription.model}")
    print(f"  output      {config.paths.output_dir}")

    font_ok = _font_ok(config)
    print(f"  caption font {'found' if font_ok else 'FALLING BACK to a system font'}")

    # A missing renderer is fatal; everything else has a workaround.
    return EXIT_OK if checks[0][1] and checks[1][1] else EXIT_ERROR


# ── helpers ──────────────────────────────────────────────────────────────────
def _load_config(args) -> Config:
    overrides: dict = {}
    if getattr(args, "seed", None) is not None:
        overrides["seed"] = args.seed
    if getattr(args, "output_dir", None):
        overrides["paths"] = {"output_dir": args.output_dir}
    return Config.load(getattr(args, "config", None), overrides=overrides or None)


def _load_job(args) -> Job:
    if args.job:
        return Job.from_json_file(args.job)

    if not args.audio:
        raise ValueError("provide a job file, or --audio with --name")

    name = args.name or Path(args.audio).stem
    keywords = [k.strip() for k in (args.keywords or "").split(",") if k.strip()]
    return Job(
        name=name,
        audio=args.audio,
        title=args.title or name,
        keywords=keywords,
        visual_plan=_load_plan(args.plan),
    )


def _load_plan(path: str | None):
    if not path:
        return []
    from shortsmith.models import VisualSegment

    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("visual_plan", [])
    return [seg for seg in (VisualSegment.from_dict(item) for item in raw) if seg is not None]


def _module_ok(name: str) -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _ffmpeg_ok() -> bool:
    import shutil

    if shutil.which("ffmpeg"):
        return True
    try:
        import imageio_ffmpeg

        return bool(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:  # noqa: BLE001 - any failure means "not usable"
        return False


def _font_ok(config: Config) -> bool:
    return any(
        Path(candidate).expanduser().exists() for candidate in config.captions.font_candidates
    )


# ── parser ───────────────────────────────────────────────────────────────────
def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shortsmith",
        description="Turn a voiceover into a captioned vertical short.",
    )
    parser.add_argument("--version", action="version", version=f"shortsmith {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-c", "--config", help="path to a .toml/.yaml config file")
    common.add_argument("-v", "--verbose", action="store_true", help="debug logging")

    render = subparsers.add_parser("render", parents=[common], help="render a short")
    render.add_argument("job", nargs="?", help="job JSON file")
    render.add_argument("--audio", help="voiceover file (instead of a job file)")
    render.add_argument("--name", help="output name; defaults to the audio filename")
    render.add_argument("--title", help="title written into the sidecar")
    render.add_argument("--keywords", help="comma-separated B-roll search terms")
    render.add_argument("--plan", help="visual plan JSON file")
    render.add_argument("--output-dir", help="override paths.output_dir")
    render.add_argument("--seed", type=int, help="fixed seed for a reproducible render")
    render.add_argument("--upload", help="storage backend to publish to (local, gdrive)")
    render.add_argument("--webhook", help="POST a completion payload to this URL")

    captions = subparsers.add_parser(
        "captions", parents=[common], help="render one caption PNG to preview styling"
    )
    captions.add_argument("text", help="caption text")
    captions.add_argument("--out", default="caption.png", help="output PNG path")

    init = subparsers.add_parser("init", parents=[common], help="write a starter config")
    init.add_argument("--path", default="shortsmith.toml", help="config file to create")
    init.add_argument("--force", action="store_true", help="overwrite an existing file")

    subparsers.add_parser("doctor", parents=[common], help="check the install and config")

    return parser


_STARTER_CONFIG = """\
# shortsmith configuration — every key here is optional.
# Full reference: https://github.com/yo-seb/shortsmith#configuration

[paths]
output_dir = "./workdir/output"
cache_dir  = "./workdir/cache"
music_dir  = "./workdir/music"   # drop background tracks here
fonts_dir  = "./fonts"

[providers]
# Tried in order. "local" needs no API key — point it at your own footage.
order = ["local", "pexels"]
local_media_dir = "./workdir/media"
# Or set SHORTSMITH_PROVIDERS_PEXELS_API_KEY in the environment.
pexels_api_key = ""
# Used to pad a plan shorter than the audio. Make these fit your niche.
fallback_keywords = []

[captions]
font_candidates = ["./fonts/Montserrat-BlackItalic.ttf"]
font_size = 82
highlight_color = [255, 214, 10]

[transcription]
backend = "faster-whisper"   # or "whisper", or "none" to skip captions
model = "small"

[watermark]
text = ""   # e.g. "@yourhandle"

[video]
width = 1080
height = 1920
fps = 30
"""


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
