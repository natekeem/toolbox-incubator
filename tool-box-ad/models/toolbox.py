"""Standard ToolBox API response wrapper (`CommonResponse`)."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel


class CommonResponse(BaseModel):
    success: bool = True
    data: Any = None
    message: Optional[str] = None
