# Contributing

Thanks for taking a look. Bug reports and small focused PRs are both welcome.

## Setup

```bash
git clone https://github.com/yo-seb/shortsmith
cd shortsmith
pip install -e ".[dev]"
pytest
```

The suite runs in a couple of seconds and needs no ffmpeg, no moviepy and no
speech model. That is deliberate — see below.

To exercise the actual encoder:

```bash
pip install -e ".[render]"
python scripts/smoke_render.py
```

That synthesises its own audio and media, renders a small video, and asserts
the result is a real MP4 with an audio track. It is what CI runs.

## How the code is laid out

```
src/shortsmith/
  config.py        defaults, file loading, env overrides
  models.py        Job, VisualSegment, MediaAsset
  plan.py          keyword timing — pure functions
  assets.py        keyword -> local file, caching, no-repeat rule
  captions/
    group.py       word timings -> on-screen chunks (pure)
    render.py      chunks -> PNGs (Pillow only)
    transcribe.py  whisper / faster-whisper backends
  providers/       stock sources behind a Protocol
  storage/         output destinations behind a Protocol
  video/           moviepy — clips, sequencing, audio mix, encode
  cli.py
```

**The layering rule:** anything that can avoid importing moviepy should. Caption
layout, plan normalisation, config and asset resolution are all pure enough to
test directly, which is why the suite is fast and why contributors do not need
a working ffmpeg to change caption styling. Please keep new logic on the light
side of that line where you can.

## Adding a stock provider

Implement `search()` and register the class:

```python
from shortsmith.providers import register
from shortsmith.models import MediaCandidate, MediaKind


@register("yoursource")
class YourProvider:
    def __init__(self, config):
        # Raise here if it cannot be configured — the caller skips it.
        ...

    def search(self, query, count, kind=None):
        return [MediaCandidate(kind=MediaKind.VIDEO, url=..., credit=...)]
```

Return `[]` on failure rather than raising, so one unavailable source does not
fail a whole render. Add it to the import list in `providers/build()` and cover
it with a test that does not hit the network — `tests/test_assets.py` has a
`FakeProvider` to copy.

## Style

- `ruff check .` and `ruff format .` before pushing; CI enforces both.
- Comments should explain *why*, especially where something looks odd. Most of
  the fiddly code here exists to work around a specific visual bug, and a note
  saying which one is worth more than a description of the mechanics.
- Public functions get a docstring. Private helpers get one when the name is
  not enough.

## Tests

New behaviour needs a test. The useful ones here tend to assert a property
rather than a snapshot — "every fitted line is inside the safe width", "no
asset is used twice", "the plan covers the whole duration" — because the exact
pixel output is allowed to change and those guarantees are not.

Avoid tests that need the network, ffmpeg, or a model download. If something
genuinely cannot be covered without them, put it in `scripts/smoke_render.py`.

## Reporting a rendering bug

Rendering problems are hard to debug from a description. Please include:

- The `.json` sidecar next to the output — it has the resolved config, the
  plan and every asset used.
- `shortsmith doctor` output.
- Your config file, with secrets removed.
- For a visual issue, a frame or a short clip.

Captions specifically: `shortsmith captions "YOUR TEXT" --out bug.png`
reproduces most caption bugs without rendering video at all, and that PNG is
the single most useful thing to attach.
