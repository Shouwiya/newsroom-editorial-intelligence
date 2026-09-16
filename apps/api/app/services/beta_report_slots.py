"""Synthetic beta report configuration, not upload classification or collection."""

from datetime import time

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.enums import Provenance
from app.models import Channel, Organization

KEY = "beta_report_slots"


class SlotChannel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str = Field(min_length=1, max_length=36)
    program: str = Field(min_length=1, max_length=120)

    @field_validator("program", mode="before")
    @classmethod
    def normalize_title(cls, value: object) -> object:
        return " ".join(value.split()) if isinstance(value, str) else value


class SlotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    broadcast_time: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    columns: list[SlotChannel] = Field(min_length=5, max_length=5)


def slot_label(clock: str) -> str:
    value = time.fromisoformat(clock)
    minutes = f":{value.minute:02}" if value.minute else ""
    period = "AM" if value.hour < 12 else "PM"
    return f"{value.hour % 12 or 12}{minutes}{period}"


def create_slot(db: Session, organization_id: str, payload: SlotCreate) -> str:
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(404, "Synthetic workspace unavailable")
    channels = list(db.scalars(select(Channel).where(Channel.organization_id == organization_id)))
    expected = {channel.id for channel in channels}
    if len(channels) != 5 or any(
        not channel.synthetic or channel.provenance != Provenance.DEMO for channel in channels
    ):
        raise HTTPException(409, "Slots are available only in the five-channel synthetic beta")
    if {column.channel_id for column in payload.columns} != expected:
        raise HTTPException(422, "Choose each of this workspace's five channels exactly once")
    existing = list(org.branding.get(KEY, []))
    if payload.broadcast_time in {"19:00", "20:00", "22:00"} | {
        slot["broadcast_time"] for slot in existing
    }:
        raise HTTPException(409, "This time slot already exists")
    if len(existing) >= 12:
        raise HTTPException(422, "This beta supports up to twelve additional slots")
    label = slot_label(payload.broadcast_time)
    new = {**org.branding, KEY: [*existing, {**payload.model_dump(), "label": label}]}
    # Compare-and-swap avoids silently losing another administrator's simultaneous edit.
    result = db.execute(
        update(Organization)
        .where(Organization.id == organization_id, Organization.branding == org.branding)
        .values(branding=new)
        .returning(Organization.id)
        .execution_options(synchronize_session=False)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(409, "Workspace changed. Reload and try again")
    db.expire(org)
    return label
