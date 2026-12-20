"""Local filesystem, Cloudinary and Cloudflare R2 storage helpers."""
import os
from urllib.parse import quote

import boto3
import cloudinary
import cloudinary.uploader
from cloudinary.utils import cloudinary_url
from botocore.config import Config

R2_ACCOUNT_ID = os.environ.get("R2_ACCOUNT_ID", "").strip()
R2_ACCESS_KEY_ID = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
R2_SECRET_ACCESS_KEY = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
R2_BUCKET_NAME = os.environ.get("R2_BUCKET_NAME", "").strip()
R2_PUBLIC_BASE_URL = os.environ.get("R2_PUBLIC_BASE_URL", "").strip().rstrip("/")
CLOUDINARY_URL = os.environ.get("CLOUDINARY_URL", "").strip()
CLOUDINARY_ENABLED = bool(CLOUDINARY_URL)
if CLOUDINARY_ENABLED:
    cloudinary.config(cloudinary_url=CLOUDINARY_URL, secure=True)

_required = (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME)
if any(_required) and not all(_required):
    raise RuntimeError(
        "Cloudflare R2 configuration is incomplete. Set R2_ACCOUNT_ID, "
        "R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and R2_BUCKET_NAME together."
    )

R2_ENABLED = all(_required)
REMOTE_ENABLED = R2_ENABLED or CLOUDINARY_ENABLED
PROVIDER_NAME = "Cloudinary" if CLOUDINARY_ENABLED else "Cloudflare R2"
_client = None
if R2_ENABLED:
    _client = boto3.client(
        "s3",
        endpoint_url=f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        aws_access_key_id=R2_ACCESS_KEY_ID,
        aws_secret_access_key=R2_SECRET_ACCESS_KEY,
        region_name="auto",
        config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
    )


def _cloudinary_identity(key: str):
    is_thumbnail = key.startswith("t_")
    public_id, extension = os.path.splitext(key)
    return public_id, "image" if is_thumbnail else "video", extension.lstrip(".") or None


def upload_file(path: str, key: str, content_type: str) -> None:
    if CLOUDINARY_ENABLED:
        public_id, resource_type, _ = _cloudinary_identity(key)
        options = {"public_id": public_id, "resource_type": resource_type, "overwrite": True}
        if resource_type == "video":
            cloudinary.uploader.upload_large(path, **options)
        else:
            cloudinary.uploader.upload(path, **options)
    elif R2_ENABLED:
        _client.upload_file(path, R2_BUCKET_NAME, key, ExtraArgs={"ContentType": content_type})


def delete_file(key: str) -> None:
    if CLOUDINARY_ENABLED:
        public_id, resource_type, _ = _cloudinary_identity(key)
        cloudinary.uploader.destroy(public_id, resource_type=resource_type, invalidate=True)
    elif R2_ENABLED:
        _client.delete_object(Bucket=R2_BUCKET_NAME, Key=key)


def public_url(key: str) -> str | None:
    if CLOUDINARY_ENABLED:
        public_id, resource_type, extension = _cloudinary_identity(key)
        options = {"resource_type": resource_type, "secure": True}
        if extension:
            options["format"] = extension
        return cloudinary_url(public_id, **options)[0]
    if R2_ENABLED and R2_PUBLIC_BASE_URL:
        return f"{R2_PUBLIC_BASE_URL}/{quote(key, safe='')}"
    return None


def get_file(key: str, byte_range: str | None = None):
    args = {"Bucket": R2_BUCKET_NAME, "Key": key}
    if byte_range:
        args["Range"] = byte_range
    return _client.get_object(**args)
