"""A suggested priority for a complaint, from configurable rules over what the complaint says and its category.

"Priority" is the severity the system already has (Critical, High, Medium, Low): it sets the time targets, so no second
scale is added. The rules are proposals kept in system_settings (key `priority_rules`), not SPRPTA policy: an administrator
can change them without a release. The model never decides one: it can only help choose the category, and a person confirms
every suggestion. A Critical suggestion is a safety flag for the officer; it never starts a disciplinary step on its own
(only the Level 2 decision does). Nothing is suggested when no rule matches: the officer chooses.

Keywords are lower-case. The Sinhala and Tamil words are a short starting list that no native speaker has reviewed yet.
"""

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Severity, SystemSetting

SETTING_KEY = "priority_rules"

# Checked from the most serious down; the first priority with a matching rule wins. A rule matches on a phrase in the text,
# or on the category name containing one of `categories`.
DEFAULT_RULES: list[dict] = [
    {
        "priority": "Critical",
        "why": "possible immediate risk to passengers",
        "keywords": [
            "accident", "crash", "collided", "injur", "drunk", "intoxicat", "under the influence", "knife", "weapon",
            "fire", "fell off", "ran over", "red light", "overturn", "unconscious", "dragged",
            "අනතුර", "බීමත්", "விபத்து", "குடிபோதை",
        ],
        "categories": [],
    },
    {
        "priority": "High",
        "why": "possible danger or harassment",
        "keywords": [
            "reckless", "dangerous", "speeding", "very fast", "overtook", "overtaking", "blind curve", "threaten", "assault",
            "harass", "abus", "molest", "touched", "slapped", "shouted at", "forced off", "refused to stop for",
            "අන්තරායකර", "තර්ජන", "ஆபத்தான", "மிரட்ட",
        ],
        "categories": ["reckless", "dangerous", "harass", "safety"],
    },
    {
        "priority": "Medium",
        "why": "a fare, ticket or conduct matter",
        "keywords": [
            "overcharg", "charged more", "extra money", "fare", "ticket", "receipt", "change not", "balance not", "rude",
            "impolite", "refused to", "dirty", "no seat",
            "ටිකට්", "අධික ගාස්තු", "பயணச்சீட்டு", "கட்டணம்",
        ],
        "categories": ["overcharg", "staff", "behaviour", "ticket", "condition"],
    },
    {
        "priority": "Low",
        "why": "a timing or route matter",
        "keywords": ["late", "delay", "did not come", "never came", "timetable", "skipped", "cancel", "waiting long"],
        "categories": ["timetable", "route", "delay"],
    },
]


def rules(db: Session) -> list[dict]:
    row = db.get(SystemSetting, SETTING_KEY)
    saved = row.value if row is not None else None
    return saved if isinstance(saved, list) and saved else DEFAULT_RULES


def _lower(text: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text or "").casefold())


def suggest_priority(db: Session, text: str | None, category_name: str | None = None) -> dict | None:
    """The suggested priority and why, or None when no rule applies. Nothing is saved."""
    haystack, category = _lower(text), _lower(category_name)
    levels = {s.name: s.id for s in db.scalars(select(Severity))}
    for rule in rules(db):
        name = rule.get("priority")
        if name not in levels:
            continue
        found = [k for k in rule.get("keywords", []) if k and k.casefold() in haystack]
        by_category = [c for c in rule.get("categories", []) if c and c.casefold() in category]
        if not found and not by_category:
            continue
        basis = found[:5] + [f"category: {category_name}" for _ in by_category[:1]]
        return {
            "priority": name,
            "severity_id": levels[name],
            "basis": basis,
            "explanation": f"Suggested {name}: {rule.get('why', 'a configured rule matched')} ({', '.join(basis)}).",
            "safety_warning": name == "Critical",
            "status": "suggested",  # always the officer's decision; never final
        }
    return None
