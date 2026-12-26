"""Private Neon Object Storage for uploads in serverless deployments."""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import RedirectResponse

BUCKET = os.getenv("MEDIA_BUCKET", "uploads")
UPLOAD_TTL = 900
MEDIA_TYPES = {
    ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav", ".ogg": "audio/ogg",
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/mp4",
}


def enabled() -> bool:
    return bool(os.getenv("AWS_ENDPOINT_URL_S3"))


def remote(path: str | None) -> bool:
    return bool(path and path.startswith("media/"))


@lru_cache(maxsize=1)
def client():
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3", endpoint_url=os.environ["AWS_ENDPOINT_URL_S3"],
        region_name=os.environ["AWS_REGION"],
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                      request_checksum_calculation="when_required",
                      response_checksum_validation="when_required"),
    )


def content_type(path: str) -> str:
    extension = Path(path).suffix
    if extension == ".webm":
        return "audio/webm" if "/speaking/" in path else "video/webm"
    return MEDIA_TYPES[extension]


def prepare(prefix: str, filename: str, size: int, extensions, maximum: int) -> dict:
    extension = Path(filename).suffix.lower()
    if extension not in extensions or not 0 < size <= maximum:
        raise HTTPException(422, "Định dạng hoặc dung lượng tệp không hợp lệ")
    key = f"pending/{prefix}/{uuid4().hex}{extension}"
    media_type = content_type(key)
    form = client().generate_presigned_post(
        Bucket=BUCKET,
        Key=key,
        Fields={"Content-Type": media_type},
        Conditions=[{"Content-Type": media_type}, ["content-length-range", 1, maximum]],
        ExpiresIn=UPLOAD_TTL,
    )
    return {"key": key, **form}


def final_key(prefix: str, key: str, extensions) -> str:
    pending_prefix = f"pending/{prefix}/"
    filename = key.removeprefix(pending_prefix)
    if (not key.startswith(pending_prefix)
            or not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]+", filename)
            or Path(filename).suffix not in extensions):
        raise HTTPException(422, "Tệp tải lên không hợp lệ")
    return f"media/{prefix}/{filename}"


def promote(source: str, target: str, maximum: int) -> None:
    try:
        from botocore.exceptions import ClientError
    except ModuleNotFoundError:
        ClientError = ()  # type: ignore[assignment]

    storage = client()
    try:
        metadata = storage.head_object(Bucket=BUCKET, Key=source)
    except ClientError as exc:
        if exc.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
            raise HTTPException(422, "Chưa nhận được tệp tải lên") from exc
        raise
    if (not 0 < metadata["ContentLength"] <= maximum
            or metadata["ContentType"] != content_type(source)):
        raise HTTPException(422, "Định dạng hoặc dung lượng tệp không hợp lệ")
    storage.copy_object(
        Bucket=BUCKET, Key=target, CopySource={"Bucket": BUCKET, "Key": source},
        CopySourceIfMatch=metadata["ETag"],
    )


def redirect(path: str) -> RedirectResponse:
    url = client().generate_presigned_url(
        "get_object", Params={"Bucket": BUCKET, "Key": path}, ExpiresIn=UPLOAD_TTL,
    )
    return RedirectResponse(url, headers={"Cache-Control": "private, no-store",
                                          "Referrer-Policy": "no-referrer"})


def delete(path: str) -> None:
    client().delete_object(Bucket=BUCKET, Key=path)


def cleanup_abandoned() -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(days=1)
    storage = client()
    for page in storage.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix="pending/"):
        expired = [{"Key": item["Key"]} for item in page.get("Contents", [])
                   if item["LastModified"] < cutoff]
        if expired:
            storage.delete_objects(Bucket=BUCKET, Delete={"Objects": expired, "Quiet": True})
