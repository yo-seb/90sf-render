# Rendering from your own footage, no API keys

The fastest way to see shortsmith work. Nothing leaves your machine.

## 1. Organise some media

Name files after what they show — matching is on the filename:

```
media/
  city-skyline-night.mp4
  coffee-shop-morning.mp4
  ocean-waves-slow.jpg
  person-typing-laptop.jpg
  _any/
    abstract-gradient.mp4     # matches every query, used as filler
```

Anything under `_any/` is eligible for any keyword, which stops a render
falling back to blank cards when a specific term finds nothing.

## 2. Configure

```toml
# shortsmith.toml
[providers]
order = ["local"]
local_media_dir = "./media"

[paths]
output_dir = "./output"
cache_dir  = "./cache"

[transcription]
backend = "faster-whisper"   # "none" to skip captions entirely
model   = "tiny"             # fast, fine for a first look
```

## 3. Render

```bash
shortsmith render --audio voice.mp3 --name demo \
  --keywords "city skyline night,coffee shop morning,ocean waves"
```

## Iterating quickly

Full-size renders are slow. While tuning style, drop the resolution:

```bash
shortsmith render --audio voice.mp3 --name draft \
  --keywords "city,ocean" \
  --seed 42
```

with `width = 540`, `height = 960`, `fps = 15` in your config. `--seed` makes
the asset picks and segment lengths identical between runs, so you can compare
two caption styles without the edit changing underneath you.

To tune captions alone, skip video entirely:

```bash
shortsmith captions "THIS IS THE HOOK" --out preview.png
```
