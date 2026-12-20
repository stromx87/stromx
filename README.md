# STROMX

STROMX is a video-sharing platform built with FastAPI, SQLAlchemy and Jinja2. It includes signup/login, video uploads, a feed, HTML5 playback with HTTP range support, likes/dislikes, comments, subscriptions, search, trending videos and owner-only deletion.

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
- `DATABASE_URL`: optional SQLAlchemy database URL. PostgreSQL is supported; if omitted, STROMX uses local SQLite.
- `STROMX_DATA_DIR`: local SQLite database and uploaded-media directory (default `./data`).
- `STROMX_MAX_VIDEO_MB`: maximum upload size (default `200`).
- `STROMX_HTTPS`: set to `1` to mark session cookies HTTPS-only.
- `PORT`: hosting platform port.

For PostgreSQL, install dependencies from `requirements.txt` and set `DATABASE_URL` to the provider's connection string. Both standard `postgresql://` and legacy `postgres://` URLs are accepted. Keep credentials in hosting environment variables; never commit them to Git.

## Deployment and data durability

PostgreSQL makes account and application records durable when hosted by a managed database, but it does **not** store uploaded video files. The current media implementation still writes uploads to the app's local filesystem. On hosts with ephemeral disks, those videos can disappear after restart or redeploy.

Before a public launch, configure durable object storage (for example an S3-compatible bucket) and update media upload, playback and deletion to use it. Do not treat the PostgreSQL migration alone as complete production storage. Back up the database and object bucket separately.

## Project structure

- `app/main.py` — application routes, upload and media streaming
- `app/db.py` — database engine and paths
- `app/models.py` — SQLAlchemy models
- `app/security.py` — password hashing
- `templates/` — Jinja2 pages
- `static/` — CSS and favicon
- `seed.py` — optional demo data
- `tests/` — regression tests
