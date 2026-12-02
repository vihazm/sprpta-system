"""In-memory limiter for failed logins per client IP.

The system has no Redis or background worker, so this lives in the process.
It resets on restart and is per worker, which is acceptable for one server.
"""

import threading
import time
from collections import defaultdict, deque

from app.core.config import settings


class FailureLimiter:
    def __init__(self, limit: int | None = None) -> None:
        self._limit = limit  # how many in the window; None uses the failed-login limit from the settings
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        window = settings.ip_failure_window_minutes * 60
        q = self._failures[key]
        while q and now - q[0] > window:
            q.popleft()
        if not q:
            self._failures.pop(key, None)
            return deque()
        return q

    def retry_after(self, key: str) -> int:
        """Seconds the caller must wait, or 0 when allowed."""
        now = time.monotonic()
        with self._lock:
            q = self._prune(key, now)
            if len(q) < (self._limit or settings.ip_failure_limit):
                return 0
            window = settings.ip_failure_window_minutes * 60
            return max(1, int(window - (now - q[0])) + 1)

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune(key, now)
            self._failures[key].append(now)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


login_failures = FailureLimiter()
# Sign-up and "send a new code" requests per client IP, so the sign-up cannot be used to flood someone with codes.
signup_requests = FailureLimiter()
# Every case search of the ground staff, per person, so case IDs cannot be tried one after another.
case_searches = FailureLimiter(limit=40)
