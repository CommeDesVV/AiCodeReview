"""Per-user sliding-window rate limiter.

Thread-safe. Uses dict[user_id, deque] + threading.Lock.
"""
import time
import threading
from collections import defaultdict, deque


class RateLimiter:
    """Per-user sliding-window rate limiter.

    Each user_id gets its own time window.
    When user_id is empty (anonymous), uses a global fallback window.
    """

    def __init__(self, max_requests: int, window_sec: int = 60):
        self.max_requests = max_requests
        self.window_sec = window_sec
        self._windows: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, user_id: str = "") -> bool:
        """Check and record a request for the given user. Returns True if allowed."""
        now = time.monotonic()
        cutoff = now - self.window_sec
        key = user_id or "_anonymous"
        with self._lock:
            win = self._windows[key]
            while win and win[0] < cutoff:
                win.popleft()
            if len(win) >= self.max_requests:
                return False
            win.append(now)
            return True

    @property
    def remaining(self, user_id: str = "") -> int:
        """Number of requests still allowed for this user in the current window."""
        now = time.monotonic()
        cutoff = now - self.window_sec
        key = user_id or "_anonymous"
        with self._lock:
            win = self._windows[key]
            while win and win[0] < cutoff:
                win.popleft()
            return max(0, self.max_requests - len(win))

    def cleanup(self, max_idle_sec: int = 300):
        """Remove windows for users who haven't been active recently."""
        now = time.monotonic()
        cutoff = now - max_idle_sec
        with self._lock:
            stale = [k for k, win in self._windows.items() if not win or win[-1] < cutoff]
            for k in stale:
                del self._windows[k]
