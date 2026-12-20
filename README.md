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

For PostgreSQL, set `DATABASE_URL` to the provider's connection string. Both standard `postgresql://` and legacy `postgres://` URLs are accepted. Keep credentials in hosting environment variables; never commit them to Git.

## Cloudinary video storage (recommended for the free setup)

STROMX supports Cloudinary for hosted video and thumbnail storage. Add `CLOUDINARY_URL` to the Render service environment using the URL shown in your Cloudinary Console:

`cloudinary://API_KEY:API_SECRET@CLOUD_NAME`

Keep the value private: never commit it to GitHub or paste it into chat. With Cloudinary configured, new video uploads use Cloudinary's large-video uploader, thumbnails use image uploads, playback redirects to Cloudinary's secure CDN, and deleting a video removes its Cloudinary assets. The app can continue using local storage when no remote storage provider is configured.

If you previously configured Cloudflare R2, remove its required `R2_*` environment variables before enabling Cloudinary; configure only one remote provider at a time. Existing media files in local/ephemeral storage are not migrated automatically. Upload them again after enabling Cloudinary.

## Cloudflare R2 video storage

STROMX supports Cloudflare R2 through its S3-compatible API. When all four required R2 variables are configured (and `CLOUDINARY_URL` is not set), uploads (videos and thumbnails) are stored in R2, playback is streamed from R2 with HTTP byte-range support, and deleting a video removes its R2 objects. When neither R2 nor Cloudinary is configured, local filesystem storage remains available for development.

Set these environment variables in your hosting service:

- `R2_ACCOUNT_ID`: Cloudflare account ID.
- `R2_ACCESS_KEY_ID`: R2 API token access key ID.
- `R2_SECRET_ACCESS_KEY`: R2 API token secret access key.
- `R2_BUCKET_NAME`: existing R2 bucket name.
- `R2_PUBLIC_BASE_URL` (optional): public custom-domain base URL for the bucket, e.g. `https://media.example.com`. If omitted, STROMX proxies media through the app and preserves byte-range requests.

Create an R2 bucket and an API token with Object Read & Write permissions scoped to that bucket. Add the values as Render environment variables; do not put credentials in GitHub or `render.yaml`. For production, connect a custom domain to the bucket and set `R2_PUBLIC_BASE_URL` so video delivery can use Cloudflare's edge network. Keep the bucket private if you do not configure a public domain; app-proxied delivery will then be used.

## Deployment and data durability

Use managed PostgreSQL for durable account and application records, and Cloudflare R2 for durable video and thumbnail objects. PostgreSQL and R2 are separate services and must both be configured for durable production storage. Existing files stored on an earlier local/ephemeral disk are **not migrated automatically**; upload them again or migrate them separately before switching an existing live deployment. Back up the database and object bucket separately.

## Project structure

- `app/main.py` — application routes, upload and media streaming
- `app/db.py` — database engine and paths
- `app/models.py` — SQLAlchemy models
- `app/security.py` — password hashing
- `templates/` — Jinja2 pages
- `static/` — CSS and favicon
- `seed.py` — optional demo data
- `tests/` — regression tests
