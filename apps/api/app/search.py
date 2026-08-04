from __future__ import annotations

import unicodedata


def normalize_search_text(value: str) -> str:
    """Return deterministic comparison text without changing the stored source text."""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    characters = (
        " " if unicodedata.category(character)[0] in {"P", "S", "Z"} else character
        for character in normalized
    )
    return " ".join("".join(characters).split())
