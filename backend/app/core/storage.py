import hashlib
import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings


@dataclass(frozen=True)
class StoredObject:
    storage_key: str
    sha256: str
    size_bytes: int


class StorageBackend:
    def put_bytes(self, prefix: str, filename: str, data: bytes, content_type: str) -> StoredObject:
        raise NotImplementedError

    def get_bytes(self, storage_key: str) -> bytes:
        raise NotImplementedError


class LocalFSStorageBackend(StorageBackend):
    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def put_bytes(self, prefix: str, filename: str, data: bytes, content_type: str) -> StoredObject:
        digest = hashlib.sha256(data).hexdigest()
        safe_name = Path(filename).name.replace(" ", "_")
        rel_key = f"{prefix}/{uuid.uuid4().hex}_{safe_name}"
        dest = (self.base_dir / rel_key).resolve()
        if not str(dest).startswith(str(self.base_dir)):
            raise ValueError("Invalid storage key path.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return StoredObject(storage_key=rel_key, sha256=digest, size_bytes=len(data))

    def get_bytes(self, storage_key: str) -> bytes:
        target = (self.base_dir / storage_key).resolve()
        if not str(target).startswith(str(self.base_dir)) or not target.exists():
            raise FileNotFoundError(f"Evidence object not found: {storage_key}")
        return target.read_bytes()


class MinIOStorageBackend(StorageBackend):
    def __init__(self) -> None:
        from minio import Minio

        self.client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        self.bucket = settings.minio_bucket
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def put_bytes(self, prefix: str, filename: str, data: bytes, content_type: str) -> StoredObject:
        digest = hashlib.sha256(data).hexdigest()
        safe_name = Path(filename).name.replace(" ", "_")
        key = f"{prefix}/{uuid.uuid4().hex}_{safe_name}"
        self.client.put_object(
            self.bucket,
            key,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type or "application/octet-stream",
        )
        return StoredObject(storage_key=key, sha256=digest, size_bytes=len(data))

    def get_bytes(self, storage_key: str) -> bytes:
        resp = self.client.get_object(self.bucket, storage_key)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()


_storage_instance: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage_instance
    if _storage_instance is None:
        if settings.storage_backend.lower() == "minio":
            _storage_instance = MinIOStorageBackend()
        else:
            _storage_instance = LocalFSStorageBackend(settings.storage_local_dir)
    return _storage_instance


def reset_storage_cache() -> None:
    global _storage_instance
    _storage_instance = None
