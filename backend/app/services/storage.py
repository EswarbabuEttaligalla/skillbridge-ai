"""Private document storage: local filesystem or S3-compatible backend.

Keys are opaque, files are never web-accessible, and downloads go through
ownership-checked API endpoints. Set STORAGE_BACKEND=s3 with S3_BUCKET
(and optionally S3_ENDPOINT_URL / S3_REGION; credentials come from the
standard AWS environment chain, never from this codebase) for multi-instance
deployments. Supabase Storage requires path-style addressing and SigV4;
both are set explicitly below. The S3 path is unit-tested with a fake
client; it is not live-verified until tested against a real bucket
(see .github/workflows/test-supabase-s3.yml).
"""

import os
import uuid
from pathlib import Path

from app.core.config import get_settings

_s3_client = None

# Content types sent on upload, matching the resume allow-list in
# app/api/v1/resumes.py. Required so bucket MIME restrictions and
# download handling see the real type instead of application/octet-stream.
CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _root() -> Path:
    root = Path(get_settings().storage_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _s3_client_config():
    """botocore config for S3-compatible providers such as Supabase.

    Path-style addressing (endpoint/bucket/key) is required by Supabase
    Storage; boto3's default virtual-hosted style (bucket.endpoint/key)
    does not resolve against its endpoint. SigV4 is Supabase's expected
    signature version.
    """
    from botocore.config import Config

    return Config(signature_version="s3v4", s3={"addressing_style": "path"})


def _s3():
    global _s3_client
    if _s3_client is None:
        import boto3

        settings = get_settings()
        _s3_client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            region_name=settings.s3_region or None,
            config=_s3_client_config(),
        )
    return _s3_client


def _use_s3() -> bool:
    return get_settings().storage_backend.lower() == "s3"


def save_private(user_id: uuid.UUID, filename: str, data: bytes, s3_client=None) -> str:
    ext = Path(filename).suffix.lower()
    key = f"{user_id}/{uuid.uuid4().hex}{ext}"
    if _use_s3() or s3_client is not None:
        client = s3_client or _s3()
        client.put_object(
            Bucket=get_settings().s3_bucket,
            Key=key,
            Body=data,
            ContentType=CONTENT_TYPES.get(ext, "application/octet-stream"),
        )
        return key
    path = _root() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.chmod(path, 0o600)
    return key


def read_private(key: str, s3_client=None) -> bytes | None:
    if _use_s3() or s3_client is not None:
        client = s3_client or _s3()
        try:
            response = client.get_object(Bucket=get_settings().s3_bucket, Key=key)
            return response["Body"].read()
        except Exception:
            return None
    path = (_root() / key).resolve()
    if not str(path).startswith(str(_root().resolve())):
        return None  # path traversal guard
    return path.read_bytes() if path.exists() else None


def delete_private(key: str, s3_client=None) -> None:
    if _use_s3() or s3_client is not None:
        client = s3_client or _s3()
        client.delete_object(Bucket=get_settings().s3_bucket, Key=key)
        return
    path = (_root() / key).resolve()
    if str(path).startswith(str(_root().resolve())) and path.exists():
        path.unlink()
