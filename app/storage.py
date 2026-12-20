"""Local filesystem and Cloudflare R2 object storage helpers."""
import os
from urllib.parse import quote

import boto3
from botocore.config import Config

R2_ACCOUNT_ID = os.environ.get("R2_ACCOUNT_ID", "").strip()
R2_ACCESS_KEY_ID = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
R2_SECRET_ACCESS_KEY = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
R2_BUCKET_NAME = os.environ.get("R2_BUCKET_NAME", "").strip()
R2_PUBLIC_BASE_URL = os.environ.get("R2_PUBLIC_BASE_URL", "").strip().rstrip("/")

_required = (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME)
if any(_required) and not all(_required):
    raise RuntimeError(
        "Cloudflare R2 configuration is incomplete. Set R2_ACCOUNT_ID, "
        "R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY and R2_BUCKET_NAME together."
    )

R2_ENABLED = all(_required)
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


def upload_file(path: str, key: str, content_type: str) -> None:
    if R2_ENABLED:
        _client.upload_file(path, R2_BUCKET_NAME, key, ExtraArgs={"ContentType": content_type})


def delete_file(key: str) -> None:
    if R2_ENABLED:
        _client.delete_object(Bucket=R2_BUCKET_NAME, Key=key)


def public_url(key: str) -> str | None:
    if R2_ENABLED and R2_PUBLIC_BASE_URL:
        return f"{R2_PUBLIC_BASE_URL}/{quote(key, safe='')}"
    return None


def get_file(key: str, byte_range: str | None = None):
    args = {"Bucket": R2_BUCKET_NAME, "Key": key}
    if byte_range:
        args["Range"] = byte_range
    return _client.get_object(**args)
