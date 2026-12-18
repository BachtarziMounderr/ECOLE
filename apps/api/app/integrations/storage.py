"""Private object storage (S3-compatible: SeaweedFS locally, any S3 service in production).

Objects are never public: browsers only get short-lived presigned URLs (REQ-CNT-012). boto3 is
synchronous, so calls run in a worker thread. Tests use the in-memory backend."""

import asyncio
import functools
import threading
from typing import Any, Protocol
from urllib.parse import quote

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings

PRESIGN_SECONDS = 300  # ≤ 5 min (REQ-CNT-021): a learner who leaves loses access quickly


class StorageError(Exception):
    pass


class Storage(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...
    async def get(self, key: str) -> bytes: ...
    async def delete(self, key: str) -> None: ...
    async def copy(self, source: str, target: str) -> None: ...
    def presigned_get(self, key: str, *, filename: str, content_type: str) -> str: ...


def _disposition(filename: str) -> str:
    return f"inline; filename*=UTF-8''{quote(filename)}"


class S3Storage:
    def __init__(self) -> None:
        settings = get_settings()
        common: dict[str, Any] = {
            "aws_access_key_id": settings.s3_access_key,
            "aws_secret_access_key": settings.s3_secret_key.get_secret_value(),
            "region_name": "us-east-1",
            "config": Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        }
        self._bucket = settings.s3_bucket
        self._client = boto3.client("s3", endpoint_url=settings.s3_endpoint_url, **common)
        # Presigned URLs must name the host the browser reaches, not the internal one.
        self._public = boto3.client("s3", endpoint_url=settings.s3_public_endpoint_url, **common)
        self._bucket_ready = False
        self._lock = threading.Lock()

    def _ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        with self._lock:
            try:
                self._client.head_bucket(Bucket=self._bucket)
            except ClientError:
                self._client.create_bucket(Bucket=self._bucket)
            self._bucket_ready = True

    async def _run(self, fn: Any, /, **kwargs: Any) -> Any:
        def call() -> Any:
            self._ensure_bucket()
            return fn(Bucket=self._bucket, **kwargs)

        try:
            return await asyncio.to_thread(call)
        except ClientError as exc:
            raise StorageError(str(exc.response.get("Error", {}).get("Code", "error"))) from exc

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        await self._run(self._client.put_object, Key=key, Body=data, ContentType=content_type)

    async def get(self, key: str) -> bytes:
        response = await self._run(self._client.get_object, Key=key)
        return bytes(await asyncio.to_thread(response["Body"].read))

    async def delete(self, key: str) -> None:
        await self._run(self._client.delete_object, Key=key)

    async def copy(self, source: str, target: str) -> None:
        await self._run(
            self._client.copy_object, Key=target, CopySource={"Bucket": self._bucket, "Key": source}
        )

    def presigned_get(self, key: str, *, filename: str, content_type: str) -> str:
        return str(
            self._public.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": key,
                    "ResponseContentDisposition": _disposition(filename),
                    "ResponseContentType": content_type,
                },
                ExpiresIn=PRESIGN_SECONDS,
            )
        )


class MemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = (data, content_type)

    async def get(self, key: str) -> bytes:
        if key not in self.objects:
            raise StorageError("NoSuchKey")
        return self.objects[key][0]

    async def delete(self, key: str) -> None:
        self.objects.pop(key, None)

    async def copy(self, source: str, target: str) -> None:
        self.objects[target] = self.objects[source]

    def presigned_get(self, key: str, *, filename: str, content_type: str) -> str:
        return f"memory://{key}?expires={PRESIGN_SECONDS}&disposition={_disposition(filename)}"


@functools.cache
def get_storage() -> Storage:
    if get_settings().storage_backend == "memory":
        return MemoryStorage()
    return S3Storage()
