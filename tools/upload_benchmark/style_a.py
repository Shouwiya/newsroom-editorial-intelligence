"""Training newsroom: topic-led editions, independently maintained title inventory."""

import random

TOPICS = [
    "water allocation",
    "school meals",
    "electricity tariffs",
    "rail safety",
    "district clinics",
    "export policy",
    "farm credit",
    "city buses",
    "flood relief",
    "court backlog",
    "food prices",
    "road repairs",
]
FORMS = [
    "{p} | {t} | {d}",
    "{t}: the discussion at {p}",
    "{p} — {t}",
    "{d} {p}: {t}?",
    "{t} / {p}",
    "{p} on {t} - what changed",
    "{t} | a conversation",
    "{p}: tonight's questions",
    "{p} - Complete perspective on {t}",
    "{t} and the public response",
    "{p} | full statement on {t}",
    "Full show tonight: {p} / {t}",
]


def title(rng: random.Random, program: str, day: str, index: int) -> str:
    return rng.choice(FORMS).format(p=program, t=TOPICS[index % len(TOPICS)], d=day)
