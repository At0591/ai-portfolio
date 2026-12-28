"""Work out in code whether the kitchen is open at the time a customer asks about.

Given the opening hours, the model answered "Can I order at 5 pm?" with "Yes, you can order at 5 PM",
then said the kitchen is closed then. So code reads the time in the question, checks it against the
hours and gives the model the answer. A reply that still says yes to a closed time is sent back.

The website has a TypeScript copy (lib/askedHours.ts). Both are tested on evals/hours_cases.json.
"""

from __future__ import annotations

import re
from datetime import datetime

LUNCH = (12 * 60, 16 * 60)   # 12 PM to 4 PM
DINNER = (19 * 60, 25 * 60)  # 7 PM to 1 AM the next day
CLOCK = re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?m\b\.?", re.I)
CLOCK_24 = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b(?!\s*[ap]\.?m)", re.I)
# "at 5?" or "around 5 o'clock": customers mean the afternoon or evening.
BARE = re.compile(r"\b(?:at|by|around|after)\s+(\d{1,2})(?=\s*(?:$|[?,!]|\.(?!\d)|today|tomorrow|tonight|o.?clock))", re.I)
NOW = re.compile(r"\b(?:now|currently|are you (?:open|closed)(?! (?:at|on|by|after|every|all)))\b", re.I)
ASKS_IF_CLOSED = re.compile(r"\b(?:clos|shut)", re.I)
SAYS_YES = re.compile(r"^\W*(?:yes|yeah|yep|sure|absolutely|of course|certainly)\b", re.I)


def is_open(minutes: int) -> bool:
    return any(start <= m < end for start, end in (LUNCH, DINNER) for m in (minutes, minutes + 1440))


def clock(minutes: int) -> str:
    hour, minute = divmod(minutes, 60)
    return f"{hour % 12 or 12}{f':{minute:02d}' if minute else ''} {'AM' if hour < 12 else 'PM'}"


def asked_times(question: str, now: datetime) -> list[tuple[str, int]]:
    """Every time the customer asks about, as (label, minutes after midnight)."""
    times = []
    for hour, minute, half in CLOCK.findall(question):
        if 1 <= int(hour) <= 12 and int(minute or 0) < 60:
            times.append(int(hour) % 12 * 60 + int(minute or 0) + (720 if half.lower() == "p" else 0))
    if not times:
        times = [int(h) * 60 + int(m) for h, m in CLOCK_24.findall(question)]
    if not times:
        times = [int(h) % 12 * 60 + 720 for h in BARE.findall(question) if 1 <= int(h) <= 12]
    found = [(f"at {clock(t)}", t) for t in dict.fromkeys(times)]
    if not found and NOW.search(question):
        found.append(("right now", now.hour * 60 + now.minute))
    return found


def opening_note(question: str, now: datetime) -> str:
    """The answer for the model, or "" if the customer did not ask about a time."""
    lines = []
    for label, minutes in asked_times(question, now):
        if is_open(minutes):
            lines.append(f"The kitchen is OPEN {label}.")
        else:
            opens = "12 PM" if minutes < LUNCH[0] else "7 PM"
            lines.append(f"The kitchen is CLOSED {label} and cannot take orders then. It next opens at {opens}. "
                         f"Start the answer by saying it is closed {label}.")
    return "OPENING HOURS CHECK (worked out by the system):\n" + "\n".join(lines) if lines else ""


def opening_problems(question: str, answer: str, now: datetime) -> list[str]:
    times = asked_times(question, now)
    if not times or any(is_open(t) for _, t in times) or ASKS_IF_CLOSED.search(question):
        return []
    if SAYS_YES.search(answer):
        return [f"the kitchen is closed {times[0][0]}; do not start with yes, say it is closed and when it opens"]
    return []
