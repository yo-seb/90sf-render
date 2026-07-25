"""shortsmith — turn a voiceover into a captioned vertical short.

The public surface is deliberately small::

    from shortsmith import Config, Job, render

    job = Job(name="ep-001", audio="voice.mp3")
    render(job, Config.load("shortsmith.toml"))

Heavy dependencies (moviepy, whisper) are imported lazily, so importing this
package is cheap and the caption/planning layers stay testable on their own.
"""

from shortsmith.config import CaptionConfig, Config, VideoConfig
from shortsmith.models import Job, MediaAsset, MediaKind, VisualSegment

__version__ = "0.1.0"

__all__ = [
    "CaptionConfig",
    "Config",
    "Job",
    "MediaAsset",
    "MediaKind",
    "VideoConfig",
    "VisualSegment",
    "__version__",
    "render",
]


def render(job: "Job", config: "Config | None" = None):
    """Render ``job`` to an MP4 and return the output path.

    Thin re-export of :func:`shortsmith.video.assemble.build_video`; imported
    lazily so that ``import shortsmith`` does not pull in moviepy.
    """
    from shortsmith.video.assemble import build_video

    return build_video(job, config)
