"""DEV HARNESS STUB — Execution statistics helpers.

Target ToolBox contract (Section 2.2.2):
- `record_api_run(user, tool_id)`: best-effort counter per API key call
- `record_complete(user, tool_id)`: best-effort counter per completed user goal (e.g. recipe publish)
Both helpers must never raise or fail the caller request.
"""
from __future__ import annotations

import logging
from typing import Dict

logger = logging.getLogger("toolbox.stats")


def record_api_run(user: Dict[str, str], tool_id: str) -> None:
    try:
        logger.debug("record_api_run tool_id=%s user=%s", tool_id, user.get("id", "unknown"))
    except Exception:
        pass


def record_complete(user: Dict[str, str], tool_id: str) -> None:
    try:
        logger.debug("record_complete tool_id=%s user=%s", tool_id, user.get("id", "unknown"))
    except Exception:
        pass
