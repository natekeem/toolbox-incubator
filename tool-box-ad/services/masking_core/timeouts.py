"""Length-scaled regex timeout (ReDoS guard stays bounded: 50 ms floor, +0.45 s per 64K chars)."""
from contextvars import ContextVar

_TIMEOUT: ContextVar[float] = ContextVar("masking_regex_timeout", default=0.05)


def current_timeout() -> float:
    return _TIMEOUT.get()


def set_timeout_for_length(n: int) -> None:
    _TIMEOUT.set(round(min(8.0, 0.05 + (max(0, n) / 65536.0) * 0.45), 4))
