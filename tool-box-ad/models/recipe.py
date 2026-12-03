"""Pydantic request/response models for CyberChef Recipe Publish."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class RecipeValidateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")
    recipe_json: Any = None
    title: Optional[str] = ""
    description: Optional[str] = ""


class RecipeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")
    title: str = Field(default="")
    description: Optional[str] = ""
    category: Optional[str] = "General"
    status: Optional[str] = "published"
    visibility: Optional[str] = "authenticated"
    change_note: Optional[str] = ""
    recipe_json: Any = None


class RecipeUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    status: Optional[str] = None
    visibility: Optional[str] = None
    change_note: Optional[str] = None
    recipe_json: Any = None


class RecipeStatusUpdateRequest(BaseModel):
    status: str = ""
    visibility: Optional[str] = None


class ToolToggleRequest(BaseModel):
    status: Optional[str] = None
    enabled: Optional[bool] = None
