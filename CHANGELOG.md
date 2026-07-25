# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] — 2026-07-25

First public release. Restructured from a single-channel render script into a
general-purpose library.

### Added

- `shortsmith` CLI: `render`, `captions`, `init` and `doctor`.
- Configuration via TOML or YAML with `SHORTSMITH_*` environment overrides;
  unknown keys are rejected by name.
- Pluggable stock providers behind a `StockProvider` protocol, with `pexels`
  and `local` (a folder of your own footage — no API key needed) included.
- Pluggable storage behind a `Storage` protocol, with `local` and `gdrive`.
- `faster-whisper` transcription backend alongside `openai-whisper`, roughly 4x
  quicker on CPU and without a PyTorch dependency.
- Render sidecar JSON recording the visual plan, every asset used, stock
  credits and the resolved config, so a render can be reproduced or audited.
- `seed` setting for reproducible renders.
- Test suite that runs without moviepy, ffmpeg or a speech model, plus
  `scripts/smoke_render.py` for a real end-to-end encode.
- Examples for local-folder rendering and for webhook-driven CI rendering.

### Fixed

- Cached stock assets are keyed by source URL rather than by keyword. Two
  keywords returning the same clip previously produced two cached copies,
  which let the identical shot appear twice in one video.
- Stock attribution survives a cache hit; credits previously emptied out as
  the cache warmed up.
- Caption words are drawn from their baseline rather than their bounding box,
  so descenders no longer drift between words.
- The caption canvas grows when text cannot shrink enough to fit the safe
  width, instead of clipping both ends of the line.
- Line height is derived from font metrics rather than a fixed sample string.
- A job title auto-defaulted from the job name is no longer used as a B-roll
  search term, which produced searches for a filename slug.
- Duplicate keywords in a supplied visual plan no longer silently shorten the
  plan and leave the tail of the audio without visuals.
- Partial downloads are deleted so a retry starts clean.

### Changed

- Package published as `shortsmith` with a `src/` layout; heavy dependencies
  are optional extras.
- All channel-specific defaults removed — watermark text, fallback keywords and
  output paths are now configuration with neutral defaults.
- Dependencies are no longer installed at import time on `ImportError`;
  missing optional packages raise with the exact `pip install` command instead.
- Pillow 10+ is supported without pinning: the `Image.ANTIALIAS` constant that
  moviepy 1.x still references is restored at import time.

[Unreleased]: https://github.com/yo-seb/shortsmith/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/yo-seb/shortsmith/releases/tag/v0.1.0
