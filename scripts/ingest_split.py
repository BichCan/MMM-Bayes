"""Run the ingestion pipeline on data/processed/{train,val} and write {train,val}_ingested.

Train goes first; its per-series time origins are reused for val so both share one time axis.
Usage: uv run python scripts/ingest_split.py
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pipeline.ingestion.ingestion_pipeline import IngestionPipeline  # noqa: E402

BASE = ROOT / "data" / "processed"
logger = logging.getLogger("ingest_split")


def run_split(pipeline: IngestionPipeline, split: str, origins: dict | None) -> dict:
    out_dir = BASE / f"{split}_ingested"
    out_dir.mkdir(exist_ok=True)
    collected: dict = {}
    for path in sorted((BASE / split).glob("*.csv")):
        draft = pipeline.generate_mapping_draft(path)
        result = pipeline.execute_pipeline(draft.df_raw, draft.suggested_mapping, time_origins=origins)
        result.df_clean.to_csv(out_dir / path.name, index=False)
        fe = result.feature_engineering_result
        if fe:
            collected.update(fe.time_origins)
        logger.info("%s/%s -> %s rows, %s cols", split, path.name, *result.df_clean.shape)
    return collected


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    pipeline = IngestionPipeline()
    origins = run_split(pipeline, "train", None)
    run_split(pipeline, "val", origins)


if __name__ == "__main__":
    main()
