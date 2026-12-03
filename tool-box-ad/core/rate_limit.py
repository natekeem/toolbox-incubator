"""DEV HARNESS STUB — Rate limiter hook (이식 시 이식 대상 rate_limit 모듈로 교체)."""
from __future__ import annotations

from typing import Callable


def rate_limit(*_args, **_kwargs) -> Callable:
    """No-op decorator stub for local development."""
    def decorator(fn: Callable) -> Callable:
        return fn
    return decorator
