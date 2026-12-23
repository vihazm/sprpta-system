"""Turns what an officer hands in (an email or a photo) into text. Nothing here is written to disk."""

import html
import io
import re
from dataclasses import dataclass, field
from datetime import date
from email import message_from_bytes, policy
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

import pymupdf
from PIL import Image, ImageOps

from app.core.config import settings
from app.core.timezone import LOCAL
from app.services.complaint_attachment_service import MB, _matches_type
from app.services.complaint_intake_service import ComplaintError

MAX_EMAIL_BYTES = 10 * MB
MAX_IMAGE_BYTES = 10 * MB
MAX_IMAGE_PIXELS = 40_000_000
_OCR_LANGUAGES = {"eng": "English", "sin": "Sinhala", "tam": "Tamil"}


@dataclass
class Email:
    subject: str
    sender_name: str
    sender_address: str
    message_id: str | None
    received_on: date | None
    body: str
    attachments: list[str] = field(default_factory=list)


def _plain(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def parse_email(raw: bytes) -> Email:
    message = message_from_bytes(raw.lstrip(), policy=policy.default)
    if not (message["From"] or message["Subject"] or message["Message-ID"]):
        raise ComplaintError(422, "not_an_email", "That does not look like an email. Paste it with its headers.")

    part = message.get_body(preferencelist=("plain", "html"))
    body = ""
    if part is not None:
        try:
            body = part.get_content()
        except (LookupError, ValueError):  # an unknown or broken character set
            body = part.get_payload(decode=True).decode("utf-8", "replace")
        if part.get_content_type() == "text/html":
            body = _plain(body)
    try:
        sent = parsedate_to_datetime(str(message["Date"]))
        received_on = (sent.astimezone(LOCAL) if sent.tzinfo else sent).date()
    except (TypeError, ValueError):
        received_on = None

    name, address = parseaddr(str(message["From"] or ""))
    return Email(
        subject=str(message["Subject"] or "").strip(),
        sender_name=name.strip(),
        sender_address=address.strip().lower(),
        message_id=str(message["Message-ID"] or "").strip() or None,
        received_on=received_on,
        body=body.replace("\x00", "").strip(),
        attachments=[a.get_filename() or "unnamed file" for a in message.iter_attachments()],
    )


# ---------------------------------------------------------------- photos (the OCR built into PyMuPDF)


def photo_languages() -> list[str]:
    """The OCR languages whose language files are installed."""
    if not settings.tessdata_prefix:
        return []
    folder = Path(settings.tessdata_prefix)
    return [code for code in _OCR_LANGUAGES if (folder / f"{code}.traineddata").is_file()]


def _upright_on_white(content: bytes) -> bytes:
    """The picture as the OCR needs it: turned the way the camera held it, in colour, with no transparency."""
    image = Image.open(io.BytesIO(content))  # reads the header only, so the size is checked before decoding
    if image.width * image.height > MAX_IMAGE_PIXELS:
        raise ComplaintError(413, "file_too_large", "That picture is too large. Use a smaller one.")
    image = ImageOps.exif_transpose(image).convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", image.size, "white"), image).convert("RGB")
    out = io.BytesIO()
    flat.save(out, "PNG")
    return out.getvalue()


def read_photo(content: bytes) -> str:
    languages = photo_languages()
    if not languages:
        raise ComplaintError(503, "photo_unavailable", "Photo reading is not set up on this server. Type the text instead.")
    if len(content) > MAX_IMAGE_BYTES:
        raise ComplaintError(413, "file_too_large", "A photo can be at most 10 MB.")
    if not (_matches_type("image/jpeg", content) or _matches_type("image/png", content)):
        raise ComplaintError(415, "file_type_not_allowed", "Choose a JPG or PNG photo.")
    try:
        picture = pymupdf.Pixmap(_upright_on_white(content))
        pdf = picture.pdfocr_tobytes(language="+".join(languages), tessdata=settings.tessdata_prefix)
        with pymupdf.open(stream=pdf, filetype="pdf") as document:
            return document[0].get_text().strip()
    except ComplaintError:
        raise
    except Exception as exc:  # a damaged picture or an OCR failure
        raise ComplaintError(422, "unreadable_file", "That photo could not be read. Type the text instead.") from exc
