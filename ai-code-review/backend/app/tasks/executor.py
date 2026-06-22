"""Dedicated thread pool executor for code review tasks.

Replaces FastAPI BackgroundTasks to provide:
  - Isolated thread pool (reviews don't block API handlers)
  - Concurrency limiting via max_workers
  - Session tracking (session_id -> Future) for cancellation
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, Future

logger = logging.getLogger(__name__)


class ReviewExecutor:
    """Dedicated executor for code review tasks."""

    def __init__(self, max_workers: int = 2):
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="review",
        )
        self._futures: dict[str, Future] = {}
        self._lock = threading.Lock()

    def submit(self, session_id: str, fn, *args, **kwargs) -> Future:
        """Submit a review task. Returns immediately."""
        future = self._executor.submit(fn, *args, **kwargs)
        with self._lock:
            self._futures[session_id] = future
        future.add_done_callback(lambda _: self._on_done(session_id))
        return future

    def _on_done(self, session_id: str) -> None:
        with self._lock:
            self._futures.pop(session_id, None)

    def cancel(self, session_id: str) -> bool:
        """Attempt to cancel a running review."""
        with self._lock:
            future = self._futures.get(session_id)
        if future and not future.done():
            cancelled = future.cancel()
            if cancelled:
                logger.info("Cancelled review %s", session_id)
            return cancelled
        return False

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._futures)

    def active_session_ids(self) -> list[str]:
        with self._lock:
            return list(self._futures.keys())

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)


# Module-level singleton — set during app lifespan
review_executor: ReviewExecutor | None = None
