from __future__ import annotations

import argparse
import logging
import os
import socket
import time

from src.core.worker_config import load_worker_config
from src.database import ModelRepository, PipelineRunRepository, get_db
from src.pipeline.modeling import get_engine
from src.services.fit_runner import run_job
from src.services.file_storage import get_storage

logger = logging.getLogger("mmm.worker")

POLL_SECONDS = 2.0
STALE_CHECK_SECONDS = 60.0


def work(once: bool = False, poll_seconds: float = POLL_SECONDS) -> int:
    config = load_worker_config()
    db = get_db()
    runs, models, storage = PipelineRunRepository(db), ModelRepository(db), get_storage()
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    logger.info("Worker %s started (engine=%s)", worker_id, os.getenv("MMM_ENGINE") or "default")
    done, last_stale_check = 0, 0.0
    while True:
        if time.monotonic() - last_stale_check >= STALE_CHECK_SECONDS:
            runs.fail_stale(config.stale_after_seconds)
            last_stale_check = time.monotonic()
        job = runs.claim_next(worker_id, ["fit"])
        if job is None:
            if once:
                return done
            time.sleep(poll_seconds)
            continue
        logger.info("Running job %s (project %s)", job["run_id"], job["project_id"])
        status = run_job(
            job, runs=runs, models=models, db=db, storage=storage, engine_factory=get_engine,
            worker_id=worker_id, heartbeat_seconds=config.heartbeat_interval_seconds,
        )
        logger.info("Job %s finished: %s", job["run_id"], status)
        done += 1


def main() -> None:
    parser = argparse.ArgumentParser(description="MMM fit worker")
    parser.add_argument("--once", action="store_true", help="exit when the queue is empty")
    parser.add_argument("--poll-seconds", type=float, default=POLL_SECONDS)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        work(once=args.once, poll_seconds=args.poll_seconds)
    except KeyboardInterrupt:
        logger.info("Worker stopped")


if __name__ == "__main__":
    main()
