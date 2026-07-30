from __future__ import annotations

import base64
import binascii
from datetime import datetime

from app.errors import AppError


def encode_cursor(created_at: datetime, identifier: str) -> str:
    value = f"{created_at.isoformat()}|{identifier}".encode()
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padding = "=" * (-len(cursor) % 4)
        decoded = base64.urlsafe_b64decode(cursor + padding).decode()
        timestamp, identifier = decoded.rsplit("|", 1)
        return datetime.fromisoformat(timestamp), identifier
    except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
        raise AppError("invalid_cursor", "The pagination cursor is invalid.") from exc


def encode_offset_cursor(offset: int) -> str:
    value = f"offset:{offset}".encode()
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def decode_offset_cursor(cursor: str) -> int:
    try:
        padding = "=" * (-len(cursor) % 4)
        decoded = base64.urlsafe_b64decode(cursor + padding).decode()
        prefix, raw_offset = decoded.split(":", 1)
        offset = int(raw_offset)
        if prefix != "offset" or offset < 0:
            raise ValueError
        return offset
    except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
        raise AppError("invalid_cursor", "The pagination cursor is invalid.") from exc
