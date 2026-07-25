"""Video assembly. Everything in here imports moviepy, so it is imported lazily."""

from shortsmith.video.assemble import RenderResult, build_video

__all__ = ["RenderResult", "build_video"]
