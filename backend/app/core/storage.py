import hashlib
import io
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.core.db import get_database, get_mongo_mode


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


class GridFSStorageBackend(StorageBackend):
    """
    Stores evidence files inside MongoDB Atlas GridFS (when connected to Atlas/mongod)
    or in the `evidence_blobs` collection (when running in offline mongomock mode).
    """

    def put_bytes(self, prefix: str, filename: str, data: bytes, content_type: str) -> StoredObject:
        digest = hashlib.sha256(data).hexdigest()
        safe_name = Path(filename).name.replace(" ", "_")
        key = f"{prefix}/{uuid.uuid4().hex}_{safe_name}"
        db = get_database()
        if get_mongo_mode() != "mongomock_local":
            import gridfs

            fs = gridfs.GridFS(db)
            fs.put(
                data,
                _id=key,
                filename=safe_name,
                content_type=content_type or "application/octet-stream",
                sha256=digest,
            )
        else:
            db["evidence_blobs"].insert_one(
                {
                    "_id": key,
                    "key": key,
                    "filename": safe_name,
                    "content_type": content_type or "application/octet-stream",
                    "data": bytes(data),
                    "sha256": digest,
                    "size_bytes": len(data),
                }
            )
        return StoredObject(storage_key=key, sha256=digest, size_bytes=len(data))

    def get_bytes(self, storage_key: str) -> bytes:
        db = get_database()
        if get_mongo_mode() != "mongomock_local":
            import gridfs

            fs = gridfs.GridFS(db)
            if not fs.exists({"_id": storage_key}):
                raise FileNotFoundError(f"GridFS evidence object not found: {storage_key}")
            return fs.get(storage_key).read()

        doc = db["evidence_blobs"].find_one({"_id": storage_key})
        if doc is None:
            raise FileNotFoundError(f"Evidence blob not found: {storage_key}")
        return bytes(doc["data"])


_storage_instance: StorageBackend | None = None
_storage_backend_name: str | None = None


def get_storage() -> StorageBackend:
    global _storage_instance, _storage_backend_name
    backend = (os.getenv("STORAGE_BACKEND") or settings.storage_backend or "gridfs").strip().lower()
    if _storage_instance is None or _storage_backend_name != backend:
        if backend == "minio":
            _storage_instance = MinIOStorageBackend()
        elif backend == "local":
            _storage_instance = LocalFSStorageBackend(settings.storage_local_dir)
        else:
            _storage_instance = GridFSStorageBackend()
        _storage_backend_name = backend
    return _storage_instance


def reset_storage_cache() -> None:
    global _storage_instance, _storage_backend_name
    _storage_instance = None
    _storage_backend_name = None
