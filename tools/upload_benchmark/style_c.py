"""Held-out newsroom: noisy headline crawls and archive-desk descriptions."""

import random

TOPICS = [
    "reservoir inspection",
    "pension appeals",
    "harbour strike",
    "vaccination drive",
    "building permits",
    "sewer tenders",
    "crop insurance",
    "gas metering",
    "factory closures",
    "student transport",
    "municipal accounts",
    "voter registration",
]
FORMS = [
    "UPDATE!! {t} // {p}",
    "{p} [RELEASE] {d} - {t}",
    "From the desk: {t}. {p}",
    "{p} :: viewers react / {t}",
    "Earlier today / {p} / {t}",
    "{t} returns to the agenda...{p}",
    "{p} : the entire exchange about {t}",
    "{d} — {t}; studio {p}",
    "Breaking / {t} — {p} coming up",
    "{p} broadcast interrupted? {t}",
    "{p} ki mehfil — {t} par guftagu",
    "{p} آج کی بحث — {t}",
]


def title(rng: random.Random, program: str, day: str, index: int) -> str:
    return rng.choice(FORMS).format(p=program, t=TOPICS[index % len(TOPICS)], d=day)
