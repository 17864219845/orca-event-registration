"""进程内固定窗口限流（依据 03 §9.1）。

单进程部署（``workers=1``）下有效；多 worker 需改用 Redis 或网关限流。
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass


@dataclass
class _Window:
    started_at: float
    count: int


class FixedWindowRateLimiter:
    """每个 key 在窗口内允许 ``limit`` 次，第 ``limit + 1`` 次拒绝。"""

    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        if limit < 1 or window_seconds <= 0:
            raise ValueError("limit/window_seconds 必须为正数")
        self.limit = limit
        self.window_seconds = window_seconds
        self._windows: dict[str, _Window] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> tuple[bool, int]:
        """记录一次请求；返回 (是否允许, Retry-After 秒)。"""
        now = time.monotonic()
        with self._lock:
            window = self._windows.get(key)
            if window is None or now - window.started_at >= self.window_seconds:
                window = _Window(started_at=now, count=0)
                self._windows[key] = window
            window.count += 1
            if window.count <= self.limit:
                return True, 0
            retry_after = max(1, math.ceil(self.window_seconds - (now - window.started_at)))
            return False, retry_after

    def reset(self, key: str) -> None:
        with self._lock:
            self._windows.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._windows.clear()
