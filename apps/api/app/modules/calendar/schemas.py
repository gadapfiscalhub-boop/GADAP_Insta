"""Pydantic v2 DTOs for the Publication Calendar (`extra="forbid"`)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ScheduleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_item_id: UUID
    scheduled_at_utc: datetime
    acknowledge_quiet_hours: bool = False


class ScheduleCancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="USER_CANCELLED", min_length=2, max_length=200)


class FallbackTriggerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    force_manual: bool = False
