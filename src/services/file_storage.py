from __future__ import annotations

import os
import re
import shutil
import tempfile
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Protocol

ROOT = Path(__file__).resolve().parents[2]
S3_BACKENDS = ("r2", "s3")


class StorageConfigError(RuntimeError):
    pass


class FileStorage(Protocol):
    name: str

    def save(self, user_id: int, filename: str, data: bytes) -> str: ...
    def write(self, key: str, data: bytes) -> None: ...
    def read_bytes(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def uri(self, key: str) -> str: ...


def new_key(user_id: int, filename: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name)[-80:] or "file"
    return f"user_{user_id}/{uuid.uuid4().hex[:12]}_{safe}"


def check_key(key: str) -> str:
    parts = key.split("/")
    if not key or key.startswith("/") or "\\" in key or any(p in ("", ".", "..") for p in parts):
        raise ValueError("invalid storage key")
    return key


class LocalFileStorage:
    name = "local"

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or os.getenv("UPLOAD_DIR") or ROOT / "storage" / "uploads").resolve()

    def save(self, user_id: int, filename: str, data: bytes) -> str:
        key = new_key(user_id, filename)
        self.write(key, data)
        return key

    def write(self, key: str, data: bytes) -> None:
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read_bytes(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def delete(self, key: str) -> None:
        path = self._resolve(key)
        path.unlink(missing_ok=True)
        parent = path.parent
        if parent != self.root and parent.exists() and not any(parent.iterdir()):
            shutil.rmtree(parent, ignore_errors=True)

    def uri(self, key: str) -> str:
        return str(self._resolve(key))

    def local_path(self, key: str) -> Path:
        return self._resolve(key)

    def _resolve(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("storage key escapes the upload directory")
        return path


class S3FileStorage:
    def __init__(self, name: str, bucket: str, client: Any, prefix: str = "") -> None:
        self.name = name
        self.bucket = bucket
        self.client = client
        self.prefix = prefix.strip("/") + "/" if prefix.strip("/") else ""

    def save(self, user_id: int, filename: str, data: bytes) -> str:
        key = new_key(user_id, filename)
        self.write(key, data)
        return key

    def write(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=self._object(key), Body=data)

    def read_bytes(self, key: str) -> bytes:
        resp = self.client.get_object(Bucket=self.bucket, Key=self._object(key))
        return resp["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._object(key))

    def uri(self, key: str) -> str:
        return f"{self.name}://{self.bucket}/{self._object(key)}"

    def size(self, key: str) -> int | None:
        from botocore.exceptions import ClientError

        try:
            return int(self.client.head_object(Bucket=self.bucket, Key=self._object(key))["ContentLength"])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise

    def download_to(self, key: str, path: Path) -> None:
        self.client.download_file(self.bucket, self._object(key), str(path))

    def _object(self, key: str) -> str:
        return self.prefix + check_key(key)


def s3_settings(env: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if env is None else env)
    endpoint = env.get("STORAGE_ENDPOINT_URL", "").strip()
    account = env.get("R2_ACCOUNT_ID", "").strip()
    if not endpoint and account:
        endpoint = f"https://{account}.r2.cloudflarestorage.com"
    required = {
        "STORAGE_BUCKET": env.get("STORAGE_BUCKET", "").strip(),
        "STORAGE_ACCESS_KEY_ID": env.get("STORAGE_ACCESS_KEY_ID", "").strip(),
        "STORAGE_SECRET_ACCESS_KEY": env.get("STORAGE_SECRET_ACCESS_KEY", "").strip(),
        "R2_ACCOUNT_ID hoặc STORAGE_ENDPOINT_URL": endpoint,
    }
    missing = [k for k, v in required.items() if not v]
    if missing:
        raise StorageConfigError("Thiếu cấu hình lưu trữ đám mây: " + ", ".join(missing))
    return {
        "bucket": required["STORAGE_BUCKET"],
        "access_key": required["STORAGE_ACCESS_KEY_ID"],
        "secret_key": required["STORAGE_SECRET_ACCESS_KEY"],
        "endpoint": endpoint,
        "region": env.get("STORAGE_REGION", "").strip() or "auto",
        "prefix": env.get("STORAGE_PREFIX", "").strip(),
    }


def _build_s3(name: str) -> S3FileStorage:
    import boto3
    from botocore.config import Config

    s = s3_settings()
    client = boto3.client(
        "s3", endpoint_url=s["endpoint"], aws_access_key_id=s["access_key"], aws_secret_access_key=s["secret_key"],
        region_name=s["region"], config=Config(retries={"max_attempts": 5, "mode": "standard"}, connect_timeout=10, read_timeout=120),
    )
    return S3FileStorage(name, s["bucket"], client, s["prefix"])


_cache: dict[str, FileStorage] = {}
_lock = threading.Lock()


def get_storage() -> FileStorage:
    backend = os.getenv("FILE_STORAGE", "local").strip().lower() or "local"
    if backend == "local":
        return LocalFileStorage()
    if backend not in S3_BACKENDS:
        raise StorageConfigError(f"FILE_STORAGE='{backend}' không hợp lệ (local, r2 hoặc s3).")
    with _lock:
        if backend not in _cache:
            _cache[backend] = _build_s3(backend)
        return _cache[backend]


@contextmanager
def open_local(storage: FileStorage, key: str) -> Iterator[Path]:
    local_path = getattr(storage, "local_path", None)
    if local_path is not None:
        yield local_path(key)
        return
    tmp_dir = Path(tempfile.mkdtemp(prefix="mmm_"))
    try:
        path = tmp_dir / Path(check_key(key)).name
        downloader = getattr(storage, "download_to", None)
        if downloader is not None:
            downloader(key, path)
        else:
            path.write_bytes(storage.read_bytes(key))
        yield path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
