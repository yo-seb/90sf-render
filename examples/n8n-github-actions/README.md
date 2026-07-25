# Rendering from a webhook, on GitHub Actions

This example wires shortsmith into an automation pipeline: something (n8n,
Zapier, a cron job, your own script) fires a `repository_dispatch` event, a
GitHub Actions runner renders the short, and the finished MP4 is uploaded to
Google Drive with a callback when it is done.

## Read this first

GitHub's [Actions acceptable use policy][policy] limits Actions to work
"related to the production, testing, deployment, or publication of the software
project associated with the repository," and specifically calls out using the
runners for unrelated compute.

Running a content pipeline for a video channel on free Actions minutes is not
clearly within that. **This example is here because CI is a legitimate place to
render regression fixtures and integration outputs for the project itself.** If
you are rendering videos for publication on a schedule, run it somewhere billed
for compute — a small VPS, a container on your own machine, Modal, Fly, Cloud
Run, anything. shortsmith is a plain Python CLI; it runs anywhere ffmpeg does.

[policy]: https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies

## What is here

| File | What it does |
|---|---|
| `render.yml` | The workflow. Copy to `.github/workflows/` in your own repo. |
| `run_job.py` | Entry point: reads the dispatch payload, renders, uploads, calls back. |
| `job.example.json` | The payload shape. |
| `shortsmith.example.toml` | Config tuned for a CI runner. |

## Setup

**1. Secrets** — repo Settings → Secrets and variables → Actions:

| Secret | Needed for |
|---|---|
| `PEXELS_API_KEY` | Stock footage. Omit if you commit your own media. |
| `GDRIVE_FOLDER_ID` | Destination folder for finished MP4s. |
| `GDRIVE_SERVICE_JSON` | Service account JSON, one line. Used for **downloads**. |
| `GDRIVE_REFRESH_TOKEN` | OAuth refresh token. Used for **uploads**. |
| `GDRIVE_CLIENT_ID` | OAuth client ID. |
| `GDRIVE_CLIENT_SECRET` | OAuth client secret. |
| `CALLBACK_URL` | Optional. POSTed to when the render finishes. |

Uploads and downloads use different credentials on purpose: a service account
has no storage quota on a personal My Drive, so it can read from a shared
folder but cannot write to one. Uploading needs a real user's OAuth token. If
you use a **Shared Drive** instead, the service account can do both and you can
drop the OAuth secrets.

**2. Commit your assets** — put your caption font in `fonts/` and any
background music in `music/`. Both are read from the repo checkout.

**3. Trigger it:**

```bash
curl -X POST https://api.github.com/repos/OWNER/REPO/dispatches \
  -H "Authorization: Bearer $GITHUB_PAT" \
  -H "Accept: application/vnd.github+json" \
  -d @job.example.json
```

From an n8n HTTP Request node, the same thing with the payload built from your
workflow's variables:

```json
{
  "event_type": "render_job",
  "client_payload": {
    "name": "{{ $json.name }}",
    "title": "{{ $json.title }}",
    "description": "{{ $json.body }}",
    "tags": {{ $json.hashtags }},
    "visual_plan": {{ $json.visual_plan }},
    "audio_file_id": "{{ $json.audioFileId }}"
  }
}
```

`repository_dispatch` requires a token with `repo` write scope, so only people
who could already push can trigger a render.

## The callback

When the render finishes, `CALLBACK_URL` receives:

```json
{
  "name": "ep-014",
  "title": "Compound Interest, Explained",
  "video_id": "1xABC...",
  "duration": 58.4,
  "status": "done"
}
```

`video_id` is the Google Drive file ID — feed it to your upload step.

## Cost and timing

A 60-second short takes roughly 20–30 minutes to render on a standard runner,
plus 2–4 minutes of setup. The workflow caches pip packages and the Whisper
model, so only the first run pays the full download.

The `timeout-minutes` ceiling is set to 60. Raise it for longer videos.
