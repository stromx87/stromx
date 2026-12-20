"""STROMX video sharing application."""
import mimetypes
import os
import re
import uuid
import secrets
import time
from collections import defaultdict, deque

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from starlette.middleware.sessions import SessionMiddleware

from . import models as m
from .db import BASE_DIR, MEDIA_DIR, Base, engine, get_db, utcnow
from .security import hash_password, verify_password
from . import storage

APP_VERSION = "1.1.0"
BUILD_STAMP = "2026-12-20"
SECRET_KEY = os.environ.get("STROMX_SECRET") or secrets.token_urlsafe(48)
if (os.environ.get("RENDER") or os.environ.get("ENVIRONMENT") == "production") and not os.environ.get("STROMX_SECRET"):
    raise RuntimeError("STROMX_SECRET must be set in production.")
COOKIE_SECURE = os.environ.get("STROMX_HTTPS", "0") == "1"
MAX_VIDEO_MB = int(os.environ.get("STROMX_MAX_VIDEO_MB", "200"))
MAX_IMAGE_MB = 5
VIDEO_EXTS = {".mp4", ".webm", ".ogg", ".ogv", ".mov", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,20}$")
CHUNK = 512 * 1024

Base.metadata.create_all(bind=engine)
app = FastAPI(title="STROMX", version=APP_VERSION, docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY, same_site="lax",
                   https_only=COOKIE_SECURE, max_age=60 * 60 * 24 * 30)
app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))


def fmt_count(n):
    n = int(n or 0)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}".rstrip("0").rstrip(".") + "K"
    return str(n)


def ago(dt):
    if not dt:
        return ""
    seconds = max(int((utcnow() - dt).total_seconds()), 0)
    for limit, divisor, suffix in ((60, 1, "s"), (3600, 60, "m"), (86400, 3600, "h"),
                                   (604800, 86400, "d"), (2592000, 604800, "w"),
                                   (31536000, 2592000, "mo")):
        if seconds < limit:
            return f"{max(seconds // divisor, 1)}{suffix} ago"
    return f"{seconds // 31536000}y ago"


def fmt_size(n):
    n = int(n or 0)
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n} bytes"


templates.env.filters["fmt"] = fmt_count
templates.env.filters["ago"] = ago
templates.env.filters["size"] = fmt_size


def render(request: Request, name: str, status_code: int = 200, **ctx):
    ctx.setdefault("user", None)
    csrf_token = request.session.get("_csrf_token") or secrets.token_urlsafe(32)
    request.session["_csrf_token"] = csrf_token
    ctx.update(app_version=APP_VERSION, build_stamp=BUILD_STAMP, csrf_token=csrf_token)
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)


async def csrf_protect(request: Request):
    form = await request.form()
    supplied = str(form.get("csrf_token", ""))
    expected = request.session.get("_csrf_token", "")
    if not expected or not secrets.compare_digest(supplied, expected):
        raise HTTPException(403, "Form session expired. Refresh and try again.")

_auth_attempts = defaultdict(deque)
def auth_rate_limit(request: Request):
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    attempts = _auth_attempts[key]
    while attempts and now - attempts[0] > 600:
        attempts.popleft()
    if len(attempts) >= 10:
        raise HTTPException(429, "Too many login/signup attempts. Try again in 10 minutes.")
    attempts.append(now)

def current_user(request: Request, db: Session = Depends(get_db)):
    uid = request.session.get("uid")
    return db.get(m.User, int(uid)) if uid else None


def require_user(user):
    if not user:
        raise HTTPException(status_code=303, headers={"Location": "/login"})
    return user


def safe_name(name: str) -> str:
    return os.path.basename(name).replace("\x00", "")


def parse_range(header, size):
    """Return (start, end), None for no Range header, or False for an invalid range."""
    if not header:
        return None
    if not header.startswith("bytes=") or "," in header:
        return False
    spec = header[6:].strip()
    if "-" not in spec:
        return False
    start_s, end_s = spec.split("-", 1)
    try:
        if start_s == "":
            length = int(end_s)
            if length <= 0:
                return False
            start, end = max(size - length, 0), size - 1
        else:
            start, end = int(start_s), int(end_s) if end_s else size - 1
    except ValueError:
        return False
    end = min(end, size - 1)
    return (start, end) if 0 <= start <= end and start < size else False

def iter_file(path, start=0, length=None):
    with open(path, "rb") as fh:
        fh.seek(start)
        remaining = length
        while True:
            if remaining is not None:
                if remaining <= 0:
                    return
                data = fh.read(min(CHUNK, remaining))
                remaining -= len(data)
            else:
                data = fh.read(CHUNK)
            if not data:
                return
            yield data


def valid_file_signature(header: bytes, ext: str, image=False) -> bool:
    if image:
        return (
            (ext in {".jpg", ".jpeg"} and header.startswith(b"\xff\xd8\xff")) or
            (ext == ".png" and header.startswith(b"\x89PNG\r\n\x1a\n")) or
            (ext == ".webp" and header[:4] == b"RIFF" and header[8:12] == b"WEBP")
        )
    if ext in {".mp4", ".m4v", ".mov"}:
        return len(header) >= 8 and header[4:8] == b"ftyp"
    if ext == ".webm":
        return header.startswith(b"\x1a\x45\xdf\xa3")
    if ext in {".ogg", ".ogv"}:
        return header.startswith(b"OggS")
    return False

async def save_upload(upload: UploadFile, allowed, max_mb, prefix="", image=False):
    ext = os.path.splitext(upload.filename or "")[1].lower()
    if ext not in allowed:
        raise HTTPException(400, f"File type {ext or 'unknown'} not allowed.")
    first = await upload.read(64 * 1024)
    if not first:
        raise HTTPException(400, "The uploaded file was empty")
    if not valid_file_signature(first[:32], ext, image=image):
        raise HTTPException(400, "The file contents do not match the selected file type.")
    name = f"{prefix}{uuid.uuid4().hex}{ext}"
    path = os.path.join(MEDIA_DIR, name)
    size = 0
    try:
        with open(path, "wb") as out:
            chunk = first
            while chunk:
                size += len(chunk)
                if size > max_mb * 1024 * 1024:
                    raise ValueError("too large")
                out.write(chunk)
                chunk = await upload.read(1024 * 1024)
    except ValueError:
        if os.path.exists(path):
            os.remove(path)
        raise HTTPException(400, f"File is too large (max {max_mb} MB)")
    except Exception:
        if os.path.exists(path):
            os.remove(path)
        raise
    if storage.REMOTE_ENABLED:
        try:
            storage.upload_file(path, name, mimetypes.guess_type(name)[0] or "application/octet-stream")
        except Exception:
            if os.path.exists(path):
                os.remove(path)
            raise HTTPException(502, f"Could not store upload in {storage.PROVIDER_NAME}.")
        finally:
            if os.path.exists(path):
                os.remove(path)
    return name, size

@app.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db), user=Depends(current_user)):
    videos = (db.query(m.Video).options(joinedload(m.Video.owner))
              .order_by(m.Video.created_at.desc()).limit(48).all())
    return render(request, "index.html", user=user, videos=videos,
                  heading="Latest on STROMX", subtitle="Fresh uploads from creators")


@app.get("/trending", response_class=HTMLResponse)
def trending(request: Request, db: Session = Depends(get_db), user=Depends(current_user)):
    videos = (db.query(m.Video).options(joinedload(m.Video.owner))
              .order_by(m.Video.views.desc(), m.Video.created_at.desc()).limit(48).all())
    return render(request, "index.html", user=user, videos=videos,
                  heading="Trending", subtitle="Most watched on STROMX")


@app.get("/search", response_class=HTMLResponse)
def search(request: Request, q: str = "", db: Session = Depends(get_db), user=Depends(current_user)):
    q = q.strip()
    videos, channels = [], []
    if q:
        term = f"%{q}%"
        videos = (db.query(m.Video).options(joinedload(m.Video.owner))
                  .join(m.User, m.Video.owner_id == m.User.id)
                  .filter(or_(m.Video.title.ilike(term), m.Video.description.ilike(term),
                              m.User.username.ilike(term), m.User.display_name.ilike(term)))
                  .order_by(m.Video.views.desc()).limit(48).all())
        channels = (db.query(m.User).filter(or_(m.User.username.ilike(term),
                                                m.User.display_name.ilike(term))).limit(6).all())
    return render(request, "search.html", user=user, videos=videos, channels=channels, q=q,
                  heading=f"Results for “{q}”" if q else "Search",
                  subtitle=f"{len(videos)} video(s) found" if q else "Type something to search")


@app.get("/signup", response_class=HTMLResponse)
def signup_form(request: Request, user=Depends(current_user)):
    return render(request, "auth.html", mode="signup", user=user)


@app.post("/signup", dependencies=[Depends(csrf_protect), Depends(auth_rate_limit)])
def signup(request: Request, username: str = Form(...), display_name: str = Form(""),
           password: str = Form(...), db: Session = Depends(get_db)):
    username = username.strip().lstrip("@").lower()
    display_name = (display_name or "").strip() or username
    if not USERNAME_RE.fullmatch(username):
        return render(request, "auth.html", mode="signup",
                      error="Username must be 3-20 characters: letters, numbers or underscore.",
                      username=username, display_name=display_name)
    if len(password) < 8:
        return render(request, "auth.html", mode="signup", error="Password must be at least 8 characters.",
                      username=username, display_name=display_name)
    user = m.User(username=username, display_name=display_name[:60], password_hash=hash_password(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return render(request, "auth.html", mode="signup", error="That username is already taken.",
                      username=username, display_name=display_name)
    request.session["uid"] = user.id
    return RedirectResponse("/", status_code=303)


@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request, user=Depends(current_user)):
    return render(request, "auth.html", mode="login", user=user)


@app.post("/login", dependencies=[Depends(csrf_protect), Depends(auth_rate_limit)])
def login(request: Request, username: str = Form(...), password: str = Form(...),
          db: Session = Depends(get_db)):
    user = (db.query(m.User).filter(func.lower(m.User.username) ==
            username.strip().lstrip("@").lower()).first())
    if not user or not verify_password(password, user.password_hash):
        return render(request, "auth.html", mode="login", error="Wrong username or password.", username=username)
    request.session["uid"] = user.id
    return RedirectResponse("/", status_code=303)


@app.post("/logout", dependencies=[Depends(csrf_protect)])
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@app.get("/watch/{video_id}", response_class=HTMLResponse)
def watch(video_id: int, request: Request, db: Session = Depends(get_db), user=Depends(current_user)):
    video = (db.query(m.Video).options(joinedload(m.Video.owner))
             .filter(m.Video.id == video_id).first())
    if not video:
        raise HTTPException(404, "Video not found")
    seen = request.session.get("viewed_videos", {})
    now = int(time.time())
    last = int(seen.get(str(video_id), 0)) if isinstance(seen, dict) else 0
    if now - last >= 1800:
        video.views = (video.views or 0) + 1
        db.commit()
        seen = {k: v for k, v in seen.items() if now - int(v) < 86400} if isinstance(seen, dict) else {}
        seen[str(video_id)] = now
        request.session["viewed_videos"] = dict(list(seen.items())[-100:])
    comments = (db.query(m.Comment).options(joinedload(m.Comment.user))
                .filter(m.Comment.video_id == video.id)
                .order_by(m.Comment.created_at.desc()).all())
    likes = (db.query(func.count(m.Like.id))
             .filter(m.Like.video_id == video.id, m.Like.value == 1).scalar() or 0)
    my_like, subscribed = 0, False
    if user:
        row = db.query(m.Like).filter(m.Like.video_id == video.id, m.Like.user_id == user.id).first()
        my_like = row.value if row else 0
        subscribed = db.query(m.Subscription).filter(
            m.Subscription.subscriber_id == user.id,
            m.Subscription.channel_id == video.owner_id).first() is not None
    subs = db.query(func.count(m.Subscription.id)).filter(
        m.Subscription.channel_id == video.owner_id).scalar() or 0
    related = (db.query(m.Video).options(joinedload(m.Video.owner))
               .filter(m.Video.id != video.id).order_by(m.Video.views.desc()).limit(8).all())
    return render(request, "watch.html", user=user, v=video, comments=comments,
                  like_count=likes, my_like=my_like, subscribed=subscribed, subs=subs, related=related)


@app.post("/v/{video_id}/like", dependencies=[Depends(csrf_protect)])
def like(video_id: int, value: int = Form(...), db: Session = Depends(get_db),
         user=Depends(current_user)):
    require_user(user)
    video = db.get(m.Video, video_id)
    if not video:
        raise HTTPException(404)
    value = 1 if value >= 0 else -1
    row = db.query(m.Like).filter(m.Like.video_id == video_id, m.Like.user_id == user.id).first()
    if row and row.value == value:
        db.delete(row)
    elif row:
        row.value = value
    else:
        db.add(m.Like(user_id=user.id, video_id=video_id, value=value))
    db.commit()
    return RedirectResponse(f"/watch/{video_id}", status_code=303)


@app.post("/v/{video_id}/comment", dependencies=[Depends(csrf_protect)])
def comment(video_id: int, body: str = Form(...), db: Session = Depends(get_db),
            user=Depends(current_user)):
    require_user(user)
    if not db.get(m.Video, video_id):
        raise HTTPException(404)
    body = body.strip()
    if body:
        db.add(m.Comment(video_id=video_id, user_id=user.id, body=body[:2000]))
        db.commit()
    return RedirectResponse(f"/watch/{video_id}#comments", status_code=303)


@app.get("/c/{username}", response_class=HTMLResponse)
def channel(username: str, request: Request, db: Session = Depends(get_db), user=Depends(current_user)):
    owner = db.query(m.User).filter(func.lower(m.User.username) == username.lower()).first()
    if not owner:
        raise HTTPException(404, "Channel not found")
    videos = db.query(m.Video).options(joinedload(m.Video.owner)).filter(m.Video.owner_id == owner.id).order_by(m.Video.created_at.desc()).limit(100).all()
    subs = db.query(func.count(m.Subscription.id)).filter(m.Subscription.channel_id == owner.id).scalar() or 0
    subscribed = bool(user and db.query(m.Subscription).filter(
        m.Subscription.subscriber_id == user.id, m.Subscription.channel_id == owner.id).first())
    return render(request, "channel.html", user=user, owner=owner, videos=videos, subs=subs,
                  subscribed=subscribed, total_views=sum(v.views or 0 for v in videos))


@app.post("/subscribe/{channel_id}", dependencies=[Depends(csrf_protect)])
def subscribe(channel_id: int, request: Request, db: Session = Depends(get_db),
              user=Depends(current_user)):
    require_user(user)
    owner = db.get(m.User, channel_id)
    if not owner:
        raise HTTPException(404)
    back = request.headers.get("referer") or f"/c/{owner.username}"
    if owner.id == user.id:
        return RedirectResponse(back, status_code=303)
    row = db.query(m.Subscription).filter(
        m.Subscription.subscriber_id == user.id, m.Subscription.channel_id == channel_id).first()
    if row:
        db.delete(row)
    else:
        db.add(m.Subscription(subscriber_id=user.id, channel_id=channel_id))
    db.commit()
    return RedirectResponse(back, status_code=303)


@app.get("/upload", response_class=HTMLResponse)
def upload_form(request: Request, user=Depends(current_user)):
    require_user(user)
    return render(request, "upload.html", user=user, max_mb=MAX_VIDEO_MB)


@app.post("/upload", dependencies=[Depends(csrf_protect)])
async def upload(title: str = Form(...), description: str = Form(""), file: UploadFile = File(...),
                 thumbnail: UploadFile | None = File(None), db: Session = Depends(get_db),
                 user=Depends(current_user)):
    require_user(user)
    title = title.strip()
    if not title:
        raise HTTPException(400, "A title is required")
    filename, size = await save_upload(file, VIDEO_EXTS, MAX_VIDEO_MB)
    thumb = None
    if thumbnail and thumbnail.filename:
        try:
            thumb, _ = await save_upload(thumbnail, IMAGE_EXTS, MAX_IMAGE_MB, prefix="t_", image=True)
        except HTTPException:
            if storage.REMOTE_ENABLED:
                storage.delete_file(filename)
            else:
                local_path = os.path.join(MEDIA_DIR, filename)
                if os.path.isfile(local_path):
                    os.remove(local_path)
            raise
    video = m.Video(owner_id=user.id, title=title[:200], description=description.strip()[:5000],
                    filename=filename, thumb=thumb,
                    mime=mimetypes.guess_type(filename)[0] or "video/mp4", size=size)
    db.add(video)
    try:
        db.commit()
    except Exception:
        db.rollback()
        for key in (filename, thumb):
            if key:
                if storage.REMOTE_ENABLED:
                    storage.delete_file(key)
                else:
                    local_path = os.path.join(MEDIA_DIR, key)
                    if os.path.isfile(local_path):
                        os.remove(local_path)
        raise
    return RedirectResponse(f"/watch/{video.id}", status_code=303)


@app.post("/v/{video_id}/delete", dependencies=[Depends(csrf_protect)])
def delete_video(video_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    require_user(user)
    video = db.get(m.Video, video_id)
    if not video:
        raise HTTPException(404)
    if video.owner_id != user.id:
        raise HTTPException(403, "You can only delete your own videos")
    for filename in (video.filename, video.thumb):
        if filename:
            if storage.REMOTE_ENABLED:
                storage.delete_file(os.path.basename(filename))
            else:
                path = os.path.join(MEDIA_DIR, os.path.basename(filename))
                if os.path.isfile(path):
                    os.remove(path)
    db.delete(video)
    db.commit()
    return RedirectResponse(f"/c/{user.username}", status_code=303)


@app.get("/media/{name}")
def media(name: str, request: Request):
    key = safe_name(name)
    if storage.CLOUDINARY_ENABLED:
        public = storage.public_url(key)
        if not public:
            raise HTTPException(404, "File not found")
        return RedirectResponse(public, status_code=307)
    if storage.R2_ENABLED:
        public = storage.public_url(key)
        if public:
            return RedirectResponse(public, status_code=307)
        try:
            result = storage.get_file(key, request.headers.get("range"))
        except Exception as exc:
            error = getattr(exc, "response", {}) or {}
            code = error.get("Error", {}).get("Code")
            if code in {"NoSuchKey", "404", "NotFound"}:
                raise HTTPException(404, "File not found")
            if code in {"InvalidRange", "416"}:
                raise HTTPException(416, "Requested range is not satisfiable")
            raise HTTPException(502, "Could not retrieve media from Cloudflare R2.")
        body = result["Body"]
        headers = {"Accept-Ranges": "bytes", "Cache-Control": "public, max-age=86400"}
        if result.get("ContentLength") is not None:
            headers["Content-Length"] = str(result["ContentLength"])
        if result.get("ContentRange"):
            headers["Content-Range"] = result["ContentRange"]
        if result.get("ETag"):
            headers["ETag"] = result["ETag"]
        mime = result.get("ContentType") or mimetypes.guess_type(key)[0] or "application/octet-stream"

        def stream_r2():
            try:
                for chunk in body.iter_chunks(chunk_size=CHUNK):
                    if chunk:
                        yield chunk
            finally:
                body.close()

        return StreamingResponse(stream_r2(), status_code=206 if result.get("ContentRange") else 200,
                                 media_type=mime, headers=headers)

    path = os.path.join(MEDIA_DIR, key)
    if not os.path.isfile(path):
        raise HTTPException(404, "File not found")
    size = os.path.getsize(path)
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "public, max-age=86400"}
    rng = parse_range(request.headers.get("range"), size)
    if rng is False:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"})
    if rng:
        start, end = rng
        headers.update({"Content-Range": f"bytes {start}-{end}/{size}",
                        "Content-Length": str(end - start + 1)})
        return StreamingResponse(iter_file(path, start, end - start + 1), status_code=206,
                                 media_type=mime, headers=headers)
    headers["Content-Length"] = str(size)
    return StreamingResponse(iter_file(path), media_type=mime, headers=headers)


@app.get("/healthz")
def healthz():
    return {"status": "ok", "app": "stromx", "version": APP_VERSION}


@app.exception_handler(404)
def not_found(request: Request, exc):
    return render(request, "error.html", status_code=404, code=404,
                  message=getattr(exc, "detail", "Page not found"))


@app.exception_handler(403)
def forbidden(request: Request, exc):
    return render(request, "error.html", status_code=403, code=403,
                  message=getattr(exc, "detail", "You are not allowed to do that"))
