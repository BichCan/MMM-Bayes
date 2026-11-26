from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from src.services import file_storage as fs
from src.services.file_storage import LocalFileStorage, S3FileStorage, StorageConfigError, open_local, s3_settings

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import migrate_storage  # noqa: E402


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}

    def put_object(self, Bucket: str, Key: str, Body: bytes) -> None:
        self.objects[(Bucket, Key)] = bytes(Body)

    def get_object(self, Bucket: str, Key: str) -> dict:
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}

    def head_object(self, Bucket: str, Key: str) -> dict:
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {"ContentLength": len(self.objects[(Bucket, Key)])}

    def delete_object(self, Bucket: str, Key: str) -> None:
        self.objects.pop((Bucket, Key), None)

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None:
        Path(Filename).write_bytes(self.get_object(Bucket, Key)["Body"].read())


@pytest.fixture
def bucket() -> tuple[S3FileStorage, FakeS3]:
    client = FakeS3()
    return S3FileStorage("r2", "mmm-data", client, prefix="prod"), client


def test_s3_roundtrip_uses_prefix_and_reports_uri(bucket):
    storage, client = bucket
    key = storage.save(7, "Doanh thu 2024.csv", b"a,b\n1,2\n")

    assert key.startswith("user_7/") and key.endswith("_Doanh_thu_2024.csv")
    assert ("mmm-data", f"prod/{key}") in client.objects
    assert storage.read_bytes(key) == b"a,b\n1,2\n"
    assert storage.size(key) == 8
    assert storage.uri(key) == f"r2://mmm-data/prod/{key}"

    storage.write(key, b"x")
    assert storage.read_bytes(key) == b"x"
    storage.delete(key)
    assert storage.size(key) is None
    storage.delete(key)


@pytest.mark.parametrize("bad", ["../other/file.csv", "/abs.csv", "user_1/../../x", "user_1\\x", "", "user_1//x"])
def test_s3_rejects_keys_that_escape(bucket, bad):
    storage, _ = bucket
    with pytest.raises(ValueError):
        storage.read_bytes(bad)


def test_open_local_downloads_to_a_temp_file_and_cleans_up(bucket):
    storage, _ = bucket
    key = storage.save(1, "data.csv", b"date,rev\n2024-01-01,5\n")

    with open_local(storage, key) as path:
        assert path.read_bytes() == b"date,rev\n2024-01-01,5\n"
        assert path.name.endswith("_data.csv")
        seen = path
    assert not seen.exists() and not seen.parent.exists()


def test_open_local_uses_the_file_itself_for_local_storage(tmp_path):
    storage = LocalFileStorage(tmp_path)
    key = storage.save(1, "data.csv", b"x")
    with open_local(storage, key) as path:
        assert path == storage.local_path(key)
    assert storage.read_bytes(key) == b"x"
    assert storage.uri(key) == str(storage.local_path(key))


def test_settings_build_the_r2_endpoint_and_name_missing_values():
    s = s3_settings({"STORAGE_BUCKET": "b", "STORAGE_ACCESS_KEY_ID": "k", "STORAGE_SECRET_ACCESS_KEY": "s", "R2_ACCOUNT_ID": "abc"})
    assert s["endpoint"] == "https://abc.r2.cloudflarestorage.com"
    assert s["region"] == "auto" and s["prefix"] == ""

    custom = s3_settings({"STORAGE_BUCKET": "b", "STORAGE_ACCESS_KEY_ID": "k", "STORAGE_SECRET_ACCESS_KEY": "s",
                          "R2_ACCOUNT_ID": "abc", "STORAGE_ENDPOINT_URL": "http://localhost:9000"})
    assert custom["endpoint"] == "http://localhost:9000"

    with pytest.raises(StorageConfigError) as exc:
        s3_settings({"STORAGE_BUCKET": "b"})
    message = str(exc.value)
    assert "STORAGE_ACCESS_KEY_ID" in message and "STORAGE_SECRET_ACCESS_KEY" in message and "R2_ACCOUNT_ID" in message


def test_get_storage_rejects_unknown_backend_and_reports_missing_settings(monkeypatch):
    monkeypatch.setattr(fs, "_cache", {})
    monkeypatch.setenv("FILE_STORAGE", "dropbox")
    with pytest.raises(StorageConfigError):
        fs.get_storage()

    monkeypatch.setenv("FILE_STORAGE", "r2")
    for name in ("STORAGE_BUCKET", "STORAGE_ACCESS_KEY_ID", "STORAGE_SECRET_ACCESS_KEY", "R2_ACCOUNT_ID", "STORAGE_ENDPOINT_URL"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(StorageConfigError):
        fs.get_storage()

    monkeypatch.setenv("FILE_STORAGE", "local")
    assert isinstance(fs.get_storage(), LocalFileStorage)


def test_migration_copies_skips_and_reports_missing(tmp_path, bucket):
    target, client = bucket
    source = LocalFileStorage(tmp_path)
    new = source.save(1, "a.csv", b"aaaa")
    already = source.save(1, "b.parquet", b"bb")
    target.write(already, b"bb")
    absent = "user_1/0000_missing.csv"

    dry, dry_done = migrate_storage.copy_keys([new, already, absent], source, target, apply=False)
    assert (dry.copied, dry.skipped, dry.missing, dry.failed) == (1, 1, 1, 0)
    assert dry_done == [already]
    assert target.size(new) is None

    real, done = migrate_storage.copy_keys([new, already, absent, "../escape"], source, target, apply=True)
    assert (real.copied, real.skipped, real.missing, real.failed) == (1, 1, 1, 1)
    assert sorted(done) == sorted([new, already])
    assert target.read_bytes(new) == b"aaaa"
    assert source.local_path(new).exists()


def test_migration_marks_only_local_dataset_rows(bucket):
    target, _ = bucket

    class DB:
        def __init__(self) -> None:
            self.calls: list[tuple] = []

        def execute_write(self, sql: str, params: tuple) -> int:
            self.calls.append((sql, params))
            return 1

    db = DB()
    assert migrate_storage.mark_datasets(db, ["user_1/x.csv"], target) == 1
    sql, params = db.calls[0]
    assert "storage_backend, 'local') = 'local'" in sql
    assert params == ("r2", "r2://mmm-data/prod/user_1/x.csv", "user_1/x.csv")
