"""Validation newsroom: upload desk questions and presenter-oriented captions."""

import random

TOPICS = [
    "rent tribunal",
    "textbook delivery",
    "canal gates",
    "ambulance dispatch",
    "internet shutdown",
    "fuel subsidy",
    "teacher vacancies",
    "port congestion",
    "wage arrears",
    "sanitation levy",
    "polling stations",
    "hospital procurement",
]
FORMS = [
    "Why is {t} still unresolved? ({p})",
    "WATCH / {p} / {t}",
    "{p} asks who benefits from {t}",
    "{d}: who answers for {t}? {p}",
    "{p} revisits {t} after the break",
    "A difficult evening for {t} — {p}",
    "Full interview: {p}, {t}",
    "{p} brings both sides of {t}",
    "{t} explained, {d}",
    "Tonight at {p}: complete answers?",
    "{t} ki baat, {p}",
    "{p} se sawal: {t}",
]


def title(rng: random.Random, program: str, day: str, index: int) -> str:
    return rng.choice(FORMS).format(p=program, t=TOPICS[index % len(TOPICS)], d=day)
