# stromx

STROMX is a video-sharing platform built with FastAPI, SQLite, Jinja2 and CSS. It includes signup/login, video uploads, a feed, HTML5 playback with HTTP range support, likes/dislikes, comments, subscriptions, search, trending videos and owner-only deletion.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Open http://127.0.0.1:8000.

Optional demo data (requires ffmpeg to create sample clips):

```bash
python seed.py
```

Demo accounts can be created locally with `python seed.py`. Change their sample passwords before exposing a seeded instance publicly.

## Environment variables

- `STROMX_SECRET`: required strong session signing key in production.
- `STROMX_DATA_DIR`: database and uploaded-media directory (default `./data`).
- `STROMX_MAX_VIDEO_MB`: maximum upload size (default `200`).
- `STROMX_HTTPS`: set to `1` to mark session cookies HTTPS-only.
- `PORT`: hosting platform port.

## Deployment

The included free Render service uses ephemeral storage: SQLite data and uploaded videos are lost when the service restarts, spins down, or redeploys. This is suitable only for preview/testing. For a real launch, use a paid Render service with a persistent disk or move the database and media to durable managed services. Set `STROMX_SECRET` in the hosting environment.

## Project structure

- `app/main.py` — application routes, upload and media streaming
- `app/db.py` — database engine and paths
- `app/models.py` — SQLAlchemy models
- `app/security.py` — password hashing
- `templates/` — Jinja2 pages
- `static/` — CSS and favicon
- `seed.py` — optional demo data
