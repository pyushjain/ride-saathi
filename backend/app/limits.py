"""Bounded, process-local limit; no Redis required. No proxy headers are trusted."""
import os
import time
from collections import OrderedDict
from threading import Lock
from app.errors import ApiError


class Limiter:
    def __init__(self):
        self.buckets = OrderedDict()
        self.lock = Lock()

    def check(self, key, limit):
        window = int(time.monotonic() // 60)
        with self.lock:
            old_window, count = self.buckets.pop(key, (window, 0))
            count = count + 1 if old_window == window else 1
            self.buckets[key] = (window, count)
            while len(self.buckets) > 4096:
                self.buckets.popitem(last=False)
        if count > limit:
            raise ApiError(429, "QUOTA", "Please wait a moment and try again.")


limiter = Limiter()


def search_limit(request):
    limiter.check("search:" + (request.client.host if request.client else "unknown"), int(os.getenv("SEARCH_RPM", "60")))
