"""Copy stored files from the local upload folder to the cloud bucket and point the database at them.

Usage (from the repository root, with the bucket settings in .env or the environment):

    uv run python scripts/migrate_storage.py                 # dry run: list what would be copied
    uv run python scripts/migrate_storage.py --apply         # copy, verify size, update the database
    uv run python scripts/migrate_storage.py --apply --target r2

It covers every key the database knows: ``datasets.storage_key`` (uploads and cleaned versions) and
``model_artifacts.path`` (fit results). Keys are kept unchanged, so ``model_artifacts`` needs no update;
``datasets`` rows get ``storage_backend`` and ``file_path`` set to the bucket. Objects already in the bucket
with the same size are skipped, so the script can be re-run after an interruption. Local files are never
deleted: remove ``storage/uploads`` yourself once the app works with ``FILE_STORAGE`` set to the target.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.database import get_db  # noqa: E402  (also loads .env)
from src.services.file_storage import (  # noqa: E402
    S3_BACKENDS,
    LocalFileStorage,
    S3FileStorage,
    StorageConfigError,
    get_storage,
)

logger = logging.getLogger("migrate_storage")

KEYS_SQL = """
    SELECT storage_key AS key, 'dataset' AS source FROM datasets
     WHERE storage_key IS NOT NULL AND COALESCE(storage_backend, 'local') = 'local'
    UNION
    SELECT path AS key, 'artifact' AS source FROM model_artifacts WHERE path IS NOT NULL
"""


@dataclass(frozen=True)
class Outcome:
    copied: int = 0
    skipped: int = 0
    missing: int = 0
    failed: int = 0


def _target(name: str) -> S3FileStorage:
    os.environ["FILE_STORAGE"] = name
    storage = get_storage()
    if not isinstance(storage, S3FileStorage):
        raise StorageConfigError(f"'{name}' không phải kho đám mây.")
    return storage


def copy_keys(keys: list[str], source: LocalFileStorage, target: S3FileStorage, apply: bool) -> tuple[Outcome, list[str]]:
    """Copy each key; return the counts and the keys now safely in the bucket."""
    copied = skipped = missing = failed = 0
    done: list[str] = []
    for key in keys:
        try:
            path = source.local_path(key)
        except ValueError:
            logger.error("Bỏ qua khóa không hợp lệ: %s", key)
            failed += 1
            continue
        if not path.is_file():
            logger.warning("Thiếu tệp cục bộ: %s", key)
            missing += 1
            continue
        size = path.stat().st_size
        try:
            if target.size(key) == size:
                skipped += 1
                done.append(key)
                continue
            if not apply:
                logger.info("Sẽ chép %s (%d byte)", key, size)
                copied += 1
                continue
            target.write(key, path.read_bytes())
            if target.size(key) != size:
                raise RuntimeError("kích thước trên bucket không khớp")
        except Exception as exc:  # noqa: BLE001 — một tệp lỗi không dừng cả lần chạy
            logger.error("Không chép được %s: %s", key, exc)
            failed += 1
            continue
        logger.info("Đã chép %s", key)
        copied += 1
        done.append(key)
    return Outcome(copied, skipped, missing, failed), done


def mark_datasets(db, keys: list[str], target: S3FileStorage) -> int:
    updated = 0
    for key in keys:
        updated += db.execute_write(
            "UPDATE datasets SET storage_backend = %s, file_path = %s, updated_at = CURRENT_TIMESTAMP "
            "WHERE storage_key = %s AND COALESCE(storage_backend, 'local') = 'local'",
            (target.name, target.uri(key), key),
        )
    return updated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chuyển tệp từ thư mục cục bộ lên kho đám mây.")
    parser.add_argument("--apply", action="store_true", help="chép thật và cập nhật DB (mặc định chỉ chạy thử)")
    parser.add_argument("--target", default="r2", choices=S3_BACKENDS, help="kho đích (mặc định r2)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        target = _target(args.target)
    except StorageConfigError as exc:
        logger.error("%s", exc)
        return 2
    db = get_db()
    rows = db.execute(KEYS_SQL)
    keys = sorted({r["key"] for r in rows})
    dataset_keys = {r["key"] for r in rows if r["source"] == "dataset"}
    logger.info("%s %d tệp lên bucket %s (%s)", "Chuyển" if args.apply else "Chạy thử:", len(keys), target.bucket, target.name)
    outcome, done = copy_keys(keys, LocalFileStorage(), target, args.apply)
    if args.apply:
        updated = mark_datasets(db, [k for k in done if k in dataset_keys], target)
        logger.info("Đã cập nhật %d dòng datasets.", updated)
    logger.info("Chép %d, đã có sẵn %d, thiếu tệp %d, lỗi %d.", outcome.copied, outcome.skipped, outcome.missing, outcome.failed)
    if not args.apply:
        logger.info("Chưa thay đổi gì. Thêm --apply để chép thật.")
    return 1 if outcome.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
