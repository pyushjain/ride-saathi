"""Bounded process-local limiter. Deploy one worker or enforce shared gateway quotas."""

import math
import time
from threading import Lock

from app.core.errors import ApiError


class Limiter:
    def __init__(self):
        self.entries = {}
        self.lock = Lock()

    def check(self, key, limit):
        timestamp = time.monotonic()
        with self.lock:
            if len(self.entries) > 10000:
                self.entries = {k: v for k, v in self.entries.items() if v[0] > timestamp}
            end, count = self.entries.get(key, (timestamp + 60, 0))
            if timestamp >= end:
                end, count = timestamp + 60, 0
            if count >= limit:
                raise ApiError(
                    429,
                    "RATE_LIMITED",
                    "Request limit exceeded.",
                    headers={"Retry-After": str(max(1, math.ceil(end - timestamp)))},
                )
            self.entries[key] = (end, count + 1)
