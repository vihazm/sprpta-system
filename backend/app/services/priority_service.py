"""Suggests a severity from the words and category of a complaint. Plain rules, no model, nothing saved.

The rules are read from the system_settings row "priority_rules" when there is one, so they can be changed
without new code. They are checked from the most severe level down and the first match wins.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ComplaintCategory, Severity, SystemSetting
from app.schemas.l1_complaints import PrioritySuggestion

SETTING_KEY = "priority_rules"

# Keyed by severity name. The Sinhala and Tamil words still need checking by someone who speaks the language.
DEFAULT_RULES: dict[str, dict[str, list[str]]] = {
    "Critical": {
        "keywords": [
            "accident", "crash", "crashed", "injury", "injured", "drunk", "drunken", "weapon", "knife", "gun",
            "fire", "bleeding", "අනතුර", "බීමත්", "විපත්තු", "விபத்து", "குடிபோதை",
        ],
        "categories": [],
    },
    "High": {
        "keywords": [
            "reckless", "recklessly", "dangerous", "speeding", "harass", "harassed", "harassment", "assault",
            "assaulted", "threaten", "threatened", "threat", "racing", "හිරිහැර", "තර්ජන", "வேகமாக", "மிரட்டல்",
        ],
        "categories": ["Reckless driving"],
    },
    "Medium": {
        "keywords": [
            "overcharge", "overcharged", "overcharging", "fare", "ticket", "change not given", "balance not given",
            "rude", "scolded", "abusive", "ගාස්තු", "ටිකට්", "கட்டணம்", "டிக்கெட்",
        ],
        "categories": ["Overcharging", "Staff behaviour"],
    },
    "Low": {
        "keywords": [
            "late", "delay", "delayed", "timetable", "schedule", "did not come", "did not stop", "skipped",
            "ප්‍රමාද", "தாமதம்",
        ],
        "categories": ["Timetable or route"],
    },
}


def _mentions(text: str, keyword: str) -> bool:
    # English words are matched whole, so "late" does not match "plate". Sinhala and Tamil join endings to the
    # word, so they are matched anywhere.
    if keyword.isascii():
        return re.search(rf"(?<!\w){re.escape(keyword.lower())}(?!\w)", text) is not None
    return keyword in text


def _rules(db: Session) -> dict:
    saved = db.scalar(select(SystemSetting.value).where(SystemSetting.key == SETTING_KEY))
    return saved or DEFAULT_RULES


def suggest(db: Session, *, subject: str, description: str, category_id: int | None) -> PrioritySuggestion | None:
    text = f"{subject}\n{description}".lower()
    category = db.scalar(select(ComplaintCategory.name).where(ComplaintCategory.id == category_id))
    rules = _rules(db)
    for severity in db.scalars(select(Severity).where(Severity.is_active).order_by(Severity.rank)):
        rule = rules.get(severity.name, {})
        word = next((w for w in rule.get("keywords", []) if _mentions(text, w)), None)
        if word:
            reason = f"The complaint mentions “{word}”."
        elif category and category in rule.get("categories", []):
            reason = f"The issue category is {category}."
        else:
            continue
        return PrioritySuggestion(severity_id=severity.id, severity=severity.name, reason=reason, urgent=severity.rank == 1)
    return None
