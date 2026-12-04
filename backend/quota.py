"""Per-user limits on AI calls (DeepSeek costs money). In-memory; use Redis if you run several workers."""
import os
import time
from collections import defaultdict, deque
from typing import Deque, Dict


class AIQuotaError(Exception):
    pass


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class AIQuota:
    def __init__(self) -> None:
        self._hits: Dict[int, Deque[float]] = defaultdict(deque)

    def consume(self, user_id: int, now: float | None = None) -> None:
        per_minute = _int_env("AI_MAX_PER_MINUTE", 10)
        per_day = _int_env("AI_DAILY_LIMIT", 100)
        now = time.time() if now is None else now
        q = self._hits[user_id]
        while q and now - q[0] > 86400:
            q.popleft()
        if len(q) >= per_day:
            raise AIQuotaError(f"Daily AI limit of {per_day} requests reached. Try again tomorrow.")
        if sum(1 for t in q if now - t <= 60) >= per_minute:
            raise AIQuotaError(f"Too many AI requests. Limit is {per_minute} per minute.")
        q.append(now)

    def reset(self) -> None:
        self._hits.clear()


quota = AIQuota()
