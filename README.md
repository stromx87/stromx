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

Demo login: `stromx` / `stromx123`.

## Environment variables

- `STROMX_SECRET`: session signing key; replace the development default before production.
- `STROMX_DATA_DIR`: database and uploaded-media directory (default `./data`).
- `STROMX_MAX_VIDEO_MB`: maximum upload size (default `200`).
- `STROMX_HTTPS`: set to `1` to mark session cookies HTTPS-only.
- `PORT`: hosting platform port.

## Deployment

The repository includes `render.yaml` for Render Blueprint deployment. Configure persistent storage for `STROMX_DATA_DIR`; otherwise local uploads may be lost on redeploy. Set a strong `STROMX_SECRET` in the hosting environment.

## Project structure

- `app/main.py` — application routes, upload and media streaming
- `app/db.py` — database engine and paths
- `app/models.py` — SQLAlchemy models
- `app/security.py` — password hashing
- `templates/` — Jinja2 pages
- `static/` — CSS and favicon
- `seed.py` — optional demo data
