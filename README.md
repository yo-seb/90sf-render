# shortsmith

**Turn a voiceover into a captioned vertical short.** Give it an MP3 and some
keywords; get back a 1080×1920 MP4 with word-timed captions, stock B-roll,
Ken Burns stills and background music.

```bash
pip install "shortsmith[render,faster-whisper]"
shortsmith render --audio voice.mp3 --name my-short --keywords "city at night,ocean waves"
```

No API key needed to start — point it at a folder of your own footage and it
works offline.

---

## Why this exists

Getting captions right is the hard part of automated short-form video, and
it is where most DIY pipelines fall apart:

- **Text that overflows the frame.** A long word in a heavy font runs off the
  side. shortsmith measures every line and steps the font size down until it
  fits inside a safe area.
- **Italic glyphs getting sliced.** An italic's ink extends past its advance
  width, so the last letter of a line gets clipped by the canvas edge. Captions
  are drawn on an oversized canvas with padding sized to the stroke.
- **Words drifting off the baseline.** Each word is drawn from its baseline
  rather than its bounding box, so descenders line up instead of wobbling.
- **The same shot appearing twice in one video.** Cached assets are keyed by
  source URL, not by keyword, so two keywords that return the same stock clip
  resolve to one file — and it is used once.

The caption renderer depends only on Pillow, so you can iterate on styling
without encoding a frame of video:

```bash
shortsmith captions "SAVED \$4,000 IN ONE MONTH" --out preview.png
```

## Install

| What you want | Install |
|---|---|
| Caption images and planning only | `pip install shortsmith` |
| Render actual video | `pip install "shortsmith[render]"` |
| ...with captions (recommended) | `pip install "shortsmith[render,faster-whisper]"` |
| Everything, including Drive upload | `pip install "shortsmith[all]"` |

You also need **ffmpeg** on your PATH. `pip install imageio-ffmpeg` bundles a
copy if you would rather not install it system-wide.

Check what you have:

```bash
shortsmith doctor
```

## Quick start

```bash
shortsmith init          # writes shortsmith.toml + a workdir skeleton
```

Drop some clips or photos into `workdir/media/`, named after what they show
(`city-skyline-night.mp4`, `ocean-waves.jpg`). Then:

```bash
shortsmith render --audio voice.mp3 --name my-first-short
```

You get `workdir/output/my-first-short.mp4` and a `.json` sidecar listing the
plan, every asset used, stock credits and the exact config, so any render can
be reproduced or audited.

### Using stock footage instead

Get a free [Pexels API key](https://www.pexels.com/api/), then:

```bash
export SHORTSMITH_PROVIDERS_PEXELS_API_KEY=your_key
shortsmith render --audio voice.mp3 --name my-short --keywords "budget,city,sunrise"
```

### Driving the edit with a plan

For real control, supply a visual plan — which search term is on screen and
when. This is the natural output of an LLM writing B-roll beats alongside a
script:

```json
{
  "name": "ep-014",
  "audio": "audio/ep-014.mp3",
  "title": "Compound Interest, Explained",
  "visual_plan": [
    { "start": 0.0,  "end": 4.5,  "keyword": "coffee shop morning" },
    { "start": 4.5,  "end": 9.0,  "keyword": "stock market chart" },
    { "start": 9.0,  "end": 13.5, "keyword": "person counting money" }
  ]
}
```

```bash
shortsmith render job.json
```

Segments are retimed to sit back-to-back and clamped to the configured length
range. If the plan runs shorter than the audio, it is extended with the job's
keywords and then your configured fallbacks — the output always covers the
full voiceover.

## Configuration

Every setting has a neutral default; configure only what you want to change.
Precedence is **defaults → config file → environment**.

```toml
# shortsmith.toml
[captions]
font_candidates = ["./fonts/Montserrat-BlackItalic.ttf"]
font_size       = 82
highlight_color = [255, 214, 10]   # the accent on the key word
max_lines       = 2

[providers]
order             = ["local", "pexels"]
local_media_dir   = "./workdir/media"
fallback_keywords = ["city timelapse", "person working"]

[transcription]
backend = "faster-whisper"   # or "whisper", or "none"
model   = "small"

[watermark]
text = "@yourhandle"         # empty = no watermark

[video]
width = 1080
height = 1920
fps = 30
```

Any key can be set from the environment as `SHORTSMITH_<SECTION>_<KEY>`:

```bash
export SHORTSMITH_PROVIDERS_PEXELS_API_KEY=...
export SHORTSMITH_VIDEO_FPS=24
export SHORTSMITH_CAPTIONS_HIGHLIGHT_COLOR=0,255,0
```

Unknown keys are rejected with the offending name, so a typo fails loudly
instead of silently doing nothing.

<details>
<summary>Full settings reference</summary>

| Section | Key | Default | Notes |
|---|---|---|---|
| `video` | `width` / `height` | `1080` / `1920` | Caption sizes scale automatically |
| | `fps` | `30` | |
| | `min_segment` / `max_segment` | `3.0` / `5.0` | B-roll beat length range |
| | `transition` | `0.32` | Crossfade seconds |
| | `preset` / `codec` | `veryfast` / `libx264` | Passed to ffmpeg |
| `captions` | `enabled` | `true` | |
| | `font_size` / `min_font_size` | `82` / `58` | Shrink floor |
| | `stroke_width` | `7` | |
| | `y_fraction` | `0.66` | Vertical position |
| | `safe_width_fraction` | `0.82` | Text must fit inside this |
| | `max_words_per_group` | `5` | Words on screen at once |
| | `highlight_numbers` | `true` | Accent the first figure |
| | `uppercase` | `true` | |
| `transcription` | `backend` | `faster-whisper` | `whisper`, or `none` |
| | `model` | `small` | `tiny`…`large-v3` |
| | `device` / `compute_type` | `cpu` / `int8` | |
| `audio` | `voice_volume` / `music_volume` | `1.0` / `0.06` | |
| `providers` | `order` | `["local", "pexels"]` | First with results wins |
| | `results_per_query` | `8` | |
| `watermark` | `text` | `""` | Empty disables it |
| `paths` | `output_dir` / `cache_dir` / `music_dir` | under `./workdir` | |
| *(top level)* | `seed` | unset | Set for reproducible renders |

</details>

## Background music

Drop audio files into `paths.music_dir`. One is picked per render, looped if
short, and a random window is used so repeat renders do not all open on the
same bar. It sits at 6% volume under the voice by default.

Use music you have the rights to. Nothing is bundled.

## Python API

```python
from shortsmith import Config, Job, render

job = Job(
    name="ep-014",
    audio="audio/ep-014.mp3",
    title="Compound Interest, Explained",
    keywords=["coffee shop morning", "stock market chart"],
)
result = render(job, Config.load("shortsmith.toml"))

print(result.video, result.duration, result.caption_count)
```

## Extending it

**A new stock source** — implement `search()` and register it:

```python
from shortsmith.providers import register
from shortsmith.models import MediaCandidate, MediaKind


@register("pixabay")
class PixabayProvider:
    def __init__(self, config):
        self.key = config.pexels_api_key  # or your own config field

    def search(self, query, count, kind=None):
        return [MediaCandidate(kind=MediaKind.VIDEO, url="https://...", credit="Someone")]
```

Then add `"pixabay"` to `providers.order`. A provider that raises on
construction (missing key) or during search is logged and skipped — one dead
source never fails a render.

**A new storage backend** — implement `upload()` / `download()` per the
`Storage` protocol in `shortsmith/storage/__init__.py`.

## Automating it

`examples/n8n-github-actions/` has a complete setup that renders on a webhook
and uploads to Google Drive. See its README — including a note on GitHub
Actions' acceptable-use policy before you point a content pipeline at it.

## Performance

Rendering is CPU-bound in moviepy and is not fast: expect roughly **20–30×
realtime** on a laptop core, so a 60-second short takes 20–30 minutes at
1080×1920. Things that help:

- Render at `540×960` while iterating on style, then do a final pass at full size.
- `transcription.model = "tiny"` for drafts; `small` or better for the real thing.
- The asset cache means only the first render of a keyword pays for the download.
- `video.threads` and `video.preset` are passed straight to ffmpeg.

## Development

```bash
git clone https://github.com/yo-seb/shortsmith
cd shortsmith
pip install -e ".[dev]"
pytest
```

The test suite needs no ffmpeg, no moviepy and no speech model — caption
layout, plan normalisation, config and asset resolution are all testable on
their own, and they run in a couple of seconds.

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT — see [LICENSE](LICENSE).

The bundled Montserrat font is licensed separately under the SIL Open Font
License 1.1; see [`fonts/OFL.txt`](fonts/OFL.txt).

Stock media fetched at render time is licensed by whoever provides it. The
Pexels licence allows commercial use without attribution, but credits are
recorded in each render's sidecar JSON so you can attribute anyway.
