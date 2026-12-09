from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .uscc import UsccError, validate_uscc

PartnerType = Literal["agency", "referrer", "platform", "media"]


class ChannelApplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=128)
    partner_type: PartnerType
    uscc: str
    contact_name: str = Field(min_length=2, max_length=64)
    contact_phone: str = Field(min_length=5, max_length=32)
    intent_note: str = Field(min_length=10, max_length=2000)
    license_file_key: str = Field(min_length=3, max_length=256)
    owner_staff_id: str | None = Field(default=None, max_length=64)

    @field_validator("uscc")
    @classmethod
    def _validate_uscc(cls, value: str) -> str:
        try:
            return validate_uscc(value)
        except UsccError as exc:
            raise ValueError(str(exc)) from exc


class ChannelReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=5, max_length=1000)


class StatusChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=1000)


class TerminateIn(StatusChangeIn):
    settle_after_termination: bool = False
    agreement_version: int | None = Field(default=None, ge=1)


class AgreementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_key: str = Field(min_length=3, max_length=256)
    valid_from: date
    valid_to: date
    signed_on: date | None = None

    @model_validator(mode="after")
    def _range(self) -> "AgreementIn":
        if self.valid_to < self.valid_from:
            raise ValueError("valid_to must not be earlier than valid_from")
        return self


class AgreementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    file_key: str
    valid_from: date
    valid_to: date
    signed_on: date | None
    version: int


class ChannelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    channel_no: str
    name: str
    partner_type: str
    uscc: str
    contact_name: str
    contact_phone: str
    status: str
    owner_staff_id: str | None
    settle_after_termination: bool
    created_at: datetime
    updated_at: datetime


class ChannelListOut(BaseModel):
    items: list[ChannelOut]
    total: int


class CanSubmitReportOut(BaseModel):
    channel_id: uuid.UUID
    status: str
    can_submit_report: bool
