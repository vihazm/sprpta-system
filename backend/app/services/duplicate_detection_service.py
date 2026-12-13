"""Possible duplicate complaints: the same incident reported again, not just another complaint about the same bus.

Candidates come from PostgreSQL (same bus, registered recently). Each is then scored on what the records and the text say:
the description (BGE-M3 meaning when the model is reachable, otherwise character and word overlap, which also works for
Sinhala and Tamil), the incident date and time, the category, the route and the location. A complaint about the same bus
on another day about another matter scores low and is not asked about. Nothing is merged, rejected or deleted here: the
officer decides, and every decision is audited (complaint_intake_service.decide_duplicate).

The limits are settings (system_settings key `duplicate_detection`); the defaults below are proposals, validated against
the representative cases in tests/test_duplicate_detection.py, not official SPRPTA policy.

pgvector is not required: a bus has few recent complaints, so the vectors are compared here in Python.
"""

import math
import re
import unicodedata
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timezone import LOCAL
from app.models import Complaint, ComplaintCategory, DuplicateCheck, SystemSetting
from app.schemas.l1_complaints import DuplicateCandidate
from app.services import ai_adapter

SETTING_KEY = "duplicate_detection"
DEFAULTS: dict = {
    "window_days": 30,        # only complaints registered this recently are compared
    "show_from": 35,          # a candidate below this match is not shown at all
    "must_decide_from": 60,   # a candidate at or above this must be decided before forwarding
    "max_candidates": 5,
    "semantic_enabled": True,
    "weights": {"text": 0.5, "date": 0.2, "time": 0.1, "category": 0.1, "route": 0.05, "location": 0.05},
}


def limits(db: Session) -> dict:
    row = db.get(SystemSetting, SETTING_KEY)
    saved = row.value if row is not None and isinstance(row.value, dict) else {}
    merged = {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS and k != "weights"}}
    merged["weights"] = {**DEFAULTS["weights"], **(saved.get("weights") or {})}
    return merged


# ---------------------------------------------------------------- text similarity


def _clean(text: str | None) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text)).strip()


def _grams(text: str, n: int = 3) -> set[str]:
    padded = f" {text} "
    return {padded[i : i + n] for i in range(max(len(padded) - n + 1, 0))}


def lexical_similarity(a: str | None, b: str | None) -> float:
    """0..1 from shared character trigrams and words; script-independent, so Sinhala and Tamil work too."""
    x, y = _clean(a), _clean(b)
    if not x or not y:
        return 0.0
    gx, gy = _grams(x), _grams(y)
    chars = len(gx & gy) / len(gx | gy) if gx | gy else 0.0
    wx, wy = set(x.split()), set(y.split())
    words = len(wx & wy) / len(wx | wy) if wx | wy else 0.0
    return min(1.0, 0.6 * chars + 0.4 * words)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(p * q for p, q in zip(a, b))
    na, nb = math.sqrt(sum(p * p for p in a)), math.sqrt(sum(q * q for q in b))
    return max(0.0, dot / (na * nb)) if na and nb else 0.0


def _text_of(c: Complaint) -> str:
    return f"{c.subject or ''}. {c.description or ''}".strip(". ")[:1500]


def text_scores(mine: Complaint, others: list[Complaint], semantic: bool) -> tuple[list[float], str]:
    """A 0..1 description similarity for each candidate, and which method produced it."""
    if semantic and others:
        try:
            vectors = ai_adapter.embed([_text_of(mine)] + [_text_of(o) for o in others], ai_adapter.new_deadline())
            return [cosine(vectors[0], v) for v in vectors[1:]], "semantic"
        except ai_adapter.AiUnavailable:
            pass  # the model is not reachable: the lexical measure is used and the result says so
    return [lexical_similarity(_text_of(mine), _text_of(o)) for o in others], "lexical"


# ---------------------------------------------------------------- the other signals


def date_score(a, b) -> float | None:
    if a is None or b is None:
        return None
    gap = abs((a - b).days)
    return 1.0 if gap == 0 else 0.5 if gap == 1 else 0.15 if gap <= 3 else 0.0


def time_score(a, b) -> float | None:
    if a is None or b is None:
        return None
    gap = abs((a.hour * 60 + a.minute) - (b.hour * 60 + b.minute))
    return 1.0 if gap <= 30 else 0.6 if gap <= 90 else 0.0


def combine(parts: dict[str, float | None], weights: dict[str, float]) -> int:
    """Weighted mean over the signals that exist for this pair (a missing time or location is not held against it)."""
    used = {k: v for k, v in parts.items() if v is not None and weights.get(k, 0) > 0}
    total = sum(weights[k] for k in used)
    return round(100 * sum(weights[k] * v for k, v in used.items()) / total) if total else 0


# ---------------------------------------------------------------- candidates


def candidates_for(db: Session, complaint: Complaint) -> list[DuplicateCandidate]:
    cfg = limits(db)
    if complaint.vehicle_id is not None:
        same_bus = Complaint.vehicle_id == complaint.vehicle_id
    elif complaint.vehicle_number_entered:  # a bus with no record: matched on the number as reported
        same_bus = func.upper(Complaint.vehicle_number_entered) == complaint.vehicle_number_entered.upper()
    else:
        return []
    earlier = list(
        db.scalars(
            select(Complaint).where(
                same_bus,
                Complaint.id != complaint.id,
                Complaint.reference_number.is_not(None),
                func.coalesce(Complaint.registered_at, Complaint.created_at)
                >= datetime.now(LOCAL) - timedelta(days=int(cfg["window_days"])),
            ).order_by(Complaint.id.desc()).limit(40)
        )
    )
    if not earlier:
        return []
    chosen = dict(
        db.execute(
            select(DuplicateCheck.candidate_complaint_id, DuplicateCheck.link_type).where(DuplicateCheck.complaint_id == complaint.id)
        ).all()
    )
    texts, method = text_scores(complaint, earlier, bool(cfg["semantic_enabled"]))
    categories = {c.id: c.name for c in db.scalars(select(ComplaintCategory))}
    out = []
    for other, text in zip(earlier, texts):
        parts = {
            "text": text,
            "date": date_score(complaint.complaint_date, other.complaint_date),
            "time": time_score(complaint.incident_time, other.incident_time),
            "category": None if complaint.category_id is None or other.category_id is None else float(complaint.category_id == other.category_id),
            "route": None if complaint.route_stand_id is None or other.route_stand_id is None else float(complaint.route_stand_id == other.route_stand_id),
            "location": lexical_similarity(complaint.incident_location, other.incident_location) if complaint.incident_location and other.incident_location else None,
        }
        match = combine(parts, cfg["weights"])
        decided = chosen.get(other.id)
        if match < cfg["show_from"] and decided is None:
            continue
        reasons = [label for key, label in (("date", "same day"), ("time", "similar time"), ("category", "same category"), ("route", "same route"), ("location", "same place")) if (parts[key] or 0) >= 0.9 or (key == "date" and (parts[key] or 0) >= 0.5)]
        out.append(
            DuplicateCandidate(
                id=other.id,
                reference_number=other.reference_number,
                subject=other.subject,
                status=other.status,
                match=match,
                link_type=decided,
                must_decide=match >= cfg["must_decide_from"],
                description_match=round(100 * text),
                incident_date=other.complaint_date,
                category=categories.get(other.category_id),
                reasons=reasons,
                method=method,  # type: ignore[arg-type]
            )
        )
    return sorted(out, key=lambda c: c.match, reverse=True)[: int(cfg["max_candidates"])]
