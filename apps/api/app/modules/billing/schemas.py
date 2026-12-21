"""Strict Pydantic v2 DTOs for billing estimation and consolidation."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, field_validator


class EstimateBillingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    billing_month: date

    @field_validator("billing_month")
    @classmethod
    def must_be_first_day(cls, value: date) -> date:
        if value.day != 1:
            raise ValueError("billing_month must be the first day of the month.")
        return value


class ConsolidateBillingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notify_client: bool = True
