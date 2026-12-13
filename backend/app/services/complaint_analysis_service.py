"""Reads a complaint's text, email or image and suggests what the form could contain.

This is a rule-based reader: patterns for bus numbers, dates, times, phone numbers and fares, and the words of the
complaint categories. Every value it returns is quoted back with its place in the source, so the officer can check it.
It does not guess: a value that is not in the source stays empty and is listed as missing. It produces no confidence
percentage, because nothing here is calibrated to produce one. It reads and returns; it never saves a complaint.
"""

import html
import re
import shutil
import subprocess
import tempfile
from datetime import date, datetime
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import LOCAL
from app.models import ComplaintCategory
from app.schemas.l1_analysis import (
    Analysis,
    EmailAnalysis,
    EmailAttachment,
    Evidence,
    Extracted,
    ImageAnalysis,
    Language,
    Suggestion,
)
from app.services.complaint_intake_service import ComplaintError

ENGINE = "rule-based"
MAX_TEXT = 20000
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_EMAIL_BYTES = 10 * 1024 * 1024

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BUS = re.compile(r"(?<![A-Za-z0-9])([A-Z]{1,3})[\s-]?(\d{4})(?![A-Za-z0-9]|-\d)", re.IGNORECASE)
_ISO_DATE = re.compile(r"(?<!\d)(20\d{2})-(\d{1,2})-(\d{1,2})(?!\d)")
_DMY_DATE = re.compile(r"(?<!\d)(\d{1,2})[/.](\d{1,2})[/.](20\d{2})(?!\d)")
_MONTHS = {
    name: number
    for number, names in enumerate(
        (("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"), ("may",), ("june", "jun"),
         ("july", "jul"), ("august", "aug"), ("september", "sep", "sept"), ("october", "oct"), ("november", "nov"),
         ("december", "dec")), start=1,
    )
    for name in names
}
_DAY_MONTH = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Za-z]{3,9})\.?,?\s+(20\d{2})(?!\d)")
_MONTH_DAY = re.compile(r"(?<![A-Za-z])([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})(?!\d)")
_TIME = re.compile(r"(?<!\d)(\d{1,2})[:.](\d{2})\s*([ap]\.?m\.?)?", re.IGNORECASE)
_TIME_WORD = re.compile(r"\bat\s+(\d{1,2})\s*([ap]\.?m\.?)", re.IGNORECASE)
_MOBILE = re.compile(r"(?<!\d)(?:\+94|0)[\s-]?7\d[\s-]?\d{3}[\s-]?\d{4}(?!\d)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_FARE = re.compile(r"(?:rs\.?|lkr|රු\.?|ரூ\.?)\s*(\d[\d,]*(?:\.\d{1,2})?)", re.IGNORECASE)
_LOCATION = re.compile(r"\b(?:near|at|from|in)\s+((?:[A-Z][a-z]+)(?:\s+[A-Z][a-z]+){0,2})\b")

# Words that point to a kind of complaint. A category is suggested only when a word from its own name or from this
# list (for a category whose name contains the key) appears in the text.
_HINTS: dict[str, list[str]] = {
    "overcharg": ["overcharg", "fare", "ticket", "change", "extra money", "charged", "ගාස්තු", "கட்டணம்"],
    "behaviour": ["rude", "shout", "abus", "behav", "insult", "harass", "misbehav", "අසභ්‍ය", "கடுமையாக"],
    "reckless": ["speed", "reckless", "overtak", "overtook", "very fast", "driving fast", "blind curve", "dangerous", "accident", "brake", "වේගය", "வேகம்"],
    "timetable": ["late", "delay", "timetable", "did not come", "never came", "cancel", "skipped", "route"],
}


def _clean(text: str) -> str:
    return _CONTROL.sub("", text).replace("\r\n", "\n").replace("\r", "\n").strip()


def detect_language(text: str) -> Language:
    sinhala = sum(1 for c in text if "඀" <= c <= "෿")
    tamil = sum(1 for c in text if "஀" <= c <= "௿")
    latin = sum(1 for c in text if c.isascii() and c.isalpha())
    scripts = {name: n for name, n in (("Sinhala", sinhala), ("Tamil", tamil), ("English", latin)) if n >= 3}
    if not scripts:
        return "Unknown"
    if len(scripts) == 1:
        return next(iter(scripts))  # type: ignore[return-value]
    return "Mixed"


def _plate(match: re.Match[str]) -> str:
    return f"{match.group(1).upper()}-{match.group(2)}"


def _dates(text: str) -> list[tuple[date, re.Match[str]]]:
    found: list[tuple[date, re.Match[str]]] = []
    for m in _ISO_DATE.finditer(text):
        found.append((m, (int(m.group(1)), int(m.group(2)), int(m.group(3)))))  # type: ignore[arg-type]
    for m in _DMY_DATE.finditer(text):
        found.append((m, (int(m.group(3)), int(m.group(2)), int(m.group(1)))))  # type: ignore[arg-type]
    for m in _DAY_MONTH.finditer(text):  # 15 January 2026, 15th Jan 2026
        if (month := _MONTHS.get(m.group(2).lower())) is not None:
            found.append((m, (int(m.group(3)), month, int(m.group(1)))))  # type: ignore[arg-type]
    for m in _MONTH_DAY.finditer(text):  # January 15, 2026
        if (month := _MONTHS.get(m.group(1).lower())) is not None:
            found.append((m, (int(m.group(3)), month, int(m.group(2)))))  # type: ignore[arg-type]
    result: list[tuple[date, re.Match[str]]] = []
    today = datetime.now(LOCAL).date()
    for m, (y, mo, d) in found:  # type: ignore[misc]
        try:
            value = date(y, mo, d)
        except ValueError:
            continue
        if value <= today:  # a future date cannot be an incident date
            result.append((value, m))
    return sorted(result, key=lambda pair: pair[1].start())


def _times(text: str):
    result = []
    for m in _TIME.finditer(text):
        hour, minute, meridiem = int(m.group(1)), int(m.group(2)), (m.group(3) or "").lower().replace(".", "")
        if meridiem == "pm" and hour < 12:
            hour += 12
        if meridiem == "am" and hour == 12:
            hour = 0
        if hour < 24 and minute < 60:
            result.append((f"{hour:02d}:{minute:02d}", m))
    for m in _TIME_WORD.finditer(text):
        hour, meridiem = int(m.group(1)), m.group(2).lower().replace(".", "")
        if not 1 <= hour <= 12:
            continue
        if meridiem == "pm" and hour < 12:
            hour += 12
        if meridiem == "am" and hour == 12:
            hour = 0
        result.append((f"{hour:02d}:00", m))
    return sorted(result, key=lambda pair: pair[1].start())


def _suggest_category(text: str, categories: list[tuple[int, str]]) -> Suggestion | None:
    lowered = text.lower()
    best: tuple[int, int, str, list[str]] | None = None
    for category_id, name in categories:
        words = {w[:5] for w in re.findall(r"[a-z]{4,}", name.lower())}
        hints = [h for key, hs in _HINTS.items() if key in name.lower() or any(w.startswith(key[:5]) for w in words) for h in hs]
        matched = sorted({h for h in hints + sorted(words) if h in lowered})
        if matched and (best is None or len(matched) > len(best[3])):
            best = (len(matched), category_id, name, matched)
    if best is None:
        return None
    return Suggestion(value=best[2], category_id=best[1], basis=best[3])


def analyze_text(db: Session, raw: str, *, known_date: date | None = None) -> Analysis:
    """Analyse complaint text. `known_date` is a date already known from another source (an email's own date); it is
    never taken as the incident date, only used to flag a date in the text that is later than it."""
    text = _clean(raw)[:MAX_TEXT]
    if not text:
        raise ComplaintError(422, "empty_text", "There is no text to analyse.")
    evidence: list[Evidence] = []
    extracted = Extracted()
    conflicts: list[str] = []

    def note(field, m: re.Match[str]) -> None:
        evidence.append(Evidence(field=field, quote=m.group(0), start=m.start(), end=m.end()))

    buses = {}
    for m in _BUS.finditer(text):
        buses.setdefault(_plate(m), m)
    if buses:
        first = next(iter(buses))
        extracted.bus_number = first
        note("bus_number", buses[first])
        if len(buses) > 1:
            conflicts.append(f"More than one bus number is mentioned ({', '.join(buses)}). Check which bus it was.")

    dates = _dates(text)
    if dates:
        extracted.incident_date = dates[0][0].isoformat()
        note("incident_date", dates[0][1])
        if len({d for d, _ in dates}) > 1:
            conflicts.append("More than one date is mentioned. Check which day the incident happened.")
        if known_date and dates[0][0] > known_date:
            conflicts.append("The date in the text is later than the date the message was received.")

    times = _times(text)
    if times:
        extracted.incident_time = times[0][0]
        note("incident_time", times[0][1])
        if len({t for t, _ in times}) > 1:
            conflicts.append("More than one time is mentioned. Check when the incident happened.")

    if m := _MOBILE.search(text):
        extracted.mobile = re.sub(r"[\s-]", "", m.group(0))
        note("mobile", m)
    if m := _EMAIL.search(text):
        extracted.email = m.group(0)
        note("email", m)
    if m := _FARE.search(text):
        extracted.fare = m.group(1).replace(",", "")
        note("fare", m)

    # The subject is the first sentence that says what happened, not a greeting or the sender introducing themselves.
    sentences = [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n", text) if x.strip()]
    intro = re.compile(r"(?i)^(?:hello|hi|dear|good (?:morning|evening|afternoon)|my name is|name\s*:|i am\b|this is\b|call me|my (?:number|phone|mobile))")
    sentence = next((x for x in sentences if not intro.match(x)), sentences[0] if sentences else "")
    extracted.subject = sentence[:120] or None
    summary = text if len(text) <= 300 else text[:297].rstrip() + "..."

    categories = [(c.id, c.name) for c in db.execute(select(ComplaintCategory).where(ComplaintCategory.is_active)).scalars()]
    category = _suggest_category(text, categories)

    missing = []
    if not extracted.bus_number:
        missing.append("Bus registration number")
    if not extracted.incident_date:
        missing.append("Incident date")
    if not extracted.incident_time:
        missing.append("Incident time")
    if not (extracted.mobile or extracted.email):
        missing.append("Complainant contact (mobile or email)")
    if category is None:
        missing.append("Complaint category")

    return Analysis(
        engine=ENGINE,
        status="completed" if not missing else "partial",
        language=detect_language(text),
        summary=summary,
        extracted=extracted,
        category=category,
        missing=missing,
        conflicts=conflicts,
        evidence=evidence,
        text=text,
    )


# ---------------------------------------------------------------- email


def _body_of(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    content = part.get_content()
    if part.get_content_type() == "text/html":
        content = html.unescape(re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", content, flags=re.S | re.I))
        content = re.sub(r"[ \t]+", " ", content)
    return _clean(content)[:MAX_TEXT]


def parse_email(raw: bytes) -> dict:
    """Reads the parts of an email as data. The message is untrusted: nothing in it is run, opened or followed."""
    if not raw.strip():
        raise ComplaintError(422, "empty_email", "There is no email to read.")
    if len(raw) > MAX_EMAIL_BYTES:
        raise ComplaintError(413, "email_too_large", "The email is larger than 10 MB.")
    try:
        message = BytesParser(policy=policy.default).parsebytes(raw)
    except Exception:  # a malformed message is an input problem, not a server fault
        raise ComplaintError(422, "bad_email", "That does not look like an email (.eml) message.") from None
    if not (message["From"] or message["Subject"] or message["Date"]):
        raise ComplaintError(422, "bad_email", "That does not look like an email (.eml) message.")
    body = _body_of(message)
    if not body:
        raise ComplaintError(422, "empty_email", "The email has no readable text.")
    received = None
    known = None
    if message["Date"]:
        try:
            parsed = message["Date"].datetime
            received = parsed.isoformat()
            known = parsed.date()
        except (ValueError, TypeError, AttributeError):
            received = str(message["Date"])
    attachments = [
        EmailAttachment(
            name=_clean(part.get_filename() or "attachment")[:200],
            content_type=part.get_content_type(),
            size=len(part.get_payload(decode=True) or b""),
        )
        for part in message.iter_attachments()
    ]
    sender = _clean(str(message["From"]))[:300] if message["From"] else None
    return {
        "sender": sender,
        "subject": _clean(str(message["Subject"]))[:300] if message["Subject"] else None,
        "received": received,
        "received_date": known,
        "message_id": _clean(str(message["Message-ID"]))[:300] if message["Message-ID"] else None,
        "attachments": attachments,
        "body": body,
    }


def analyze_email(db: Session, raw: bytes) -> EmailAnalysis:
    parts = parse_email(raw)
    analysis = analyze_text(db, parts["body"], known_date=parts["received_date"])
    sender = parts["sender"]
    if sender and not analysis.extracted.email:
        # The sender's address is the complainant's contact, but it came from the header, not the body.
        m = _EMAIL.search(sender)
        if m:
            analysis.extracted.email = m.group(0)
            analysis.missing = [x for x in analysis.missing if not x.startswith("Complainant contact")]
    return EmailAnalysis(
        sender=sender,
        subject=parts["subject"],
        received=parts["received"],
        message_id=parts["message_id"],
        attachments=parts["attachments"],
        body=parts["body"],
        analysis=analysis,
    )


# ---------------------------------------------------------------- image


def _image_kind(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return None


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


def analyze_image(db: Session, data: bytes, file_name: str) -> ImageAnalysis:
    if len(data) > MAX_IMAGE_BYTES:
        raise ComplaintError(413, "image_too_large", "The image is larger than 10 MB.")
    kind = _image_kind(data)
    if kind is None:
        raise ComplaintError(415, "image_type", "Only JPG and PNG images can be read.")
    exe = shutil.which("tesseract")
    if exe is None:
        raise ComplaintError(
            503, "ocr_unavailable", "Text reading for images is not set up on this server yet. Type the text in instead."
        )
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"scan.{kind}"
        path.write_bytes(data)
        try:
            done = subprocess.run(
                [exe, str(path), "stdout", "-l", "eng", "--psm", "6"],
                capture_output=True,
                timeout=60,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise ComplaintError(504, "ocr_timeout", "Reading the image took too long. Try a smaller or clearer image.") from None
    text = _clean(done.stdout.decode("utf-8", "replace"))
    if done.returncode != 0 or len(text) < 3:
        raise ComplaintError(422, "ocr_empty", "No readable text was found in the image.")
    warnings = []
    if len(text) < 40:
        warnings.append("Very little text was read. The image may be blurry or handwritten; check the text carefully.")
    return ImageAnalysis(
        file_name=_clean(file_name)[:200] or "image",
        size=len(data),
        warnings=warnings,
        analysis=analyze_text(db, text),
    )
