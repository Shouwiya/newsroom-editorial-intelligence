from __future__ import annotations

from typing import Protocol

PRIVACY_NOTICE_VERSION = "2026-08-11"
TERMS_OF_USE_VERSION = "2026-08-11"


class LegalAcceptance(Protocol):
    privacy_policy_version: str | None
    terms_version: str | None


def has_current_legal_acceptance(user: LegalAcceptance) -> bool:
    return (
        user.privacy_policy_version == PRIVACY_NOTICE_VERSION
        and user.terms_version == TERMS_OF_USE_VERSION
    )
