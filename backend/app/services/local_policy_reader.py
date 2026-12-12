"""Find numbered clauses and preserve page ranges for the local AI1 preview.

Gazette PDFs are messy: page tags such as "4A", Sinhala headings in an old font that comes out as symbols, unreadable
characters, tables whose number, label and amount sit on separate lines, and fees such as "5000.00" that look like a
numbered heading. The splitter cleans those up so a clause holds a rule (or a table row) with its amount.
"""
import re
from collections import Counter

# A heading is a number or a named reference followed by ".", ")", ":" or " -". The delimiter must not be followed by a
# digit: without that, the amount "9000.00" would be read as clause 9000 with the text "00".
CLAUSE_START = re.compile(
    r"^\s*(?P<ref>DEMO-\d+|(?:Clause|Section|වගන්තිය)\s+\d+(?:\.\d+)*|\d+(?:\.\d+)*)"
    r"(?:[.):]|\s+-)(?!\d)\s*(?P<text>.*)$",
    re.IGNORECASE,
)
# "2.2 Licence issued to ..." and "3.1" alone on a line: a dotted number with no closing mark. Amounts such as
# "5000.00" or "150.00" are not accepted (the first part has at most three digits and the last is not "00").
DOTTED_START = re.compile(
    r"^\s*(?P<ref>\d{1,3}(?:\.\d{1,2})+)(?<!\.00)(?:\s+(?P<text>(?=[A-Za-z(\"'\u0d80-\u0dff]).*)|\s*)$"
)
# "8, Temporary license" or "8," alone on a line: some tables print the row number with a comma. Only a short number
# followed by a capital letter (or nothing) counts, so an amount such as "1,000.00" is never a heading.
COMMA_START = re.compile(r"^\s*(?P<ref>\d{1,3}),(?:\s+(?P<text>[A-Z].*)|\s*)$")
PAGE_NUMBER = re.compile(r"^(?:page\s*)?\d+(?:\s*(?:of|/)\s*\d+)?$", re.IGNORECASE)
GAZETTE_PAGE_TAG = re.compile(r"^\d{1,3}[A-Z]$")  # the "4A" or "18A" printed at the top of each gazette page
FILL_IN_LINE = re.compile(r"[.…_\-]{4,}")  # "No.: ..........." on application forms
OLD_FONT_WORD = re.compile(r"[A-Za-z][%;&^][A-Za-z]")  # "m%cd;dka;s%l": Sinhala typed in an old non-Unicode font
FORM_FIELD = re.compile(r"^[^.]{0,50}\s:$")  # "Name in full :" on an application form: a label, a space and a colon, nothing after
MAX_TEXT = 6000  # the longest clause the review page accepts
UNREADABLE = "�"
WORD = re.compile("[A-Za-z" + chr(0x0d80) + "-" + chr(0x0dff) + chr(0x0b80) + "-" + chr(0x0bff) + "]{2,}")  # a word in English, Sinhala or Tamil; a stray "00" is not a clause


def heading_of(line: str):
    return CLAUSE_START.match(line) or DOTTED_START.match(line) or COMMA_START.match(line)


EDGE_LINES = 3  # a page header or footer is among the first or last few lines of its page


def running_lines(pages: list[str]) -> set[str]:
    """Lines repeated at the top or bottom of at least half of the pages (page headers and footers).

    A line in the middle of the page does not count: a fee table repeats "1000.00" or "above offence for the first time"
    on many pages, and those belong to the rows they are in.
    """
    if len(pages) < 2:
        return set()
    counts: Counter = Counter()
    for page in pages:
        lines = [raw.strip() for raw in page.splitlines() if raw.strip()]
        counts.update(set(lines[:EDGE_LINES] + lines[-EDGE_LINES:]))
    return {line for line, seen in counts.items() if seen >= 2 and seen >= len(pages) / 2}


def clean_line(line: str) -> str | None:
    """The line without fill-in dots and unreadable marks, or None when nothing useful is left."""
    text = line.strip()
    if not text:
        return None
    letters = [c for c in text if not c.isspace()]
    if letters.count(UNREADABLE) / len(letters) > 0.3:
        return None  # a line of unreadable characters
    if len(OLD_FONT_WORD.findall(text)) >= 2:
        return None  # Sinhala in an old font: it cannot be read, so it must not become clause text
    text = FILL_IN_LINE.sub(" ", text).replace(UNREADABLE, '"')  # a lone mark is almost always a quotation mark
    return " ".join(text.split()) or None


def cap_length(clauses: list[dict]) -> list[dict]:
    """Cut a clause longer than the review limit at a sentence end, so that the admin can still save it."""
    capped = []
    for clause in clauses:
        text, part = clause["text"], 1
        while len(text) > MAX_TEXT:
            sentence_end, word_end = text.rfind(". ", 0, MAX_TEXT), text.rfind(" ", 0, MAX_TEXT)
            cut = sentence_end + 1 if sentence_end >= MAX_TEXT // 2 else word_end if word_end >= MAX_TEXT // 2 else MAX_TEXT
            capped.append({**clause, "ref": clause["ref"] if part == 1 else f"{clause['ref']} (part {part})",
                           "text": text[:cut].strip()})
            text, part = text[cut:].strip(), part + 1
        capped.append({**clause, "ref": clause["ref"] if part == 1 else f"{clause['ref']} (part {part})", "text": text})
    return capped


def unique_refs(clauses: list[dict]) -> None:
    """Give a repeated reference its page, so that a citation such as "2 (page 6)" points at one clause."""
    seen = Counter(clause["ref"] for clause in clauses)
    used: set[str] = set()
    for clause in clauses:
        ref = clause["ref"]
        if seen[ref] > 1 and ref in used:
            base, number = f"{ref} (page {clause['page_start']})", 1
            ref = base
            while ref in used:
                number += 1
                ref = f"{base} #{number}"
        used.add(ref)
        clause["ref"] = ref


def peel_sub_clauses(clause: dict, text: str, page: int, clauses: list[dict]) -> dict:
    """Add `text` to the clause, starting a new clause wherever the next sub-number of a numbered list begins.

    Some PDFs run a whole list into one line: "6. Duties: 6,1 Keep the licence. 6.2 Issue a ticket. 6.3 ...". After
    clause 6 (or 6.1) the next number is 6.1 to 6.4 (a number or two may be unreadable), written with a dot or a comma and
    followed by a capital letter, so an amount such as "Rs. 6.50" is not mistaken for a heading.
    """
    while True:
        major, _, minor = clause["ref"].partition(".")
        if not major.isdigit() or not (minor.isdigit() or not minor):
            break
        low = int(minor or 0) + 1
        minors = "|".join(str(number) for number in range(low, low + 4))
        found = re.search(rf"(?<![\d.,])({major})\s?[.,]\s?({minors})(?!\d|[.,]\d)\s+(?=[A-Z{{(\"'])", text)
        if not found:
            break
        clause["text"] = f"{clause['text']} {text[:found.start()]}".strip()
        clauses.append(clause)
        clause = {"ref": f"{found.group(1)}.{found.group(2)}", "page_start": page, "page_end": page, "text": ""}
        text = text[found.end():]
    clause["text"] = f"{clause['text']} {text}".strip()
    clause["page_end"] = page
    return clause


def drop_form_fields(clauses: list[dict]) -> list[dict]:
    """Remove blank application-form fields ("Name in full :"), which only add noise to a search."""
    return [clause for clause in clauses if not FORM_FIELD.match(clause["text"])]


def merge_tiny(clauses: list[dict]) -> list[dict]:
    """Join pieces that hold no words (a leftover amount or number) to the clause before them."""
    merged: list[dict] = []
    for clause in clauses:
        if merged and not WORD.search(clause["text"]):
            previous = merged[-1]
            previous["text"] = f"{previous['text']} {clause['ref']} {clause['text']}".strip()
            previous["page_end"] = clause["page_end"]
        else:
            merged.append(clause)
    return merged


def split_clauses(pages: list[str]) -> list[dict]:
    clauses = []
    current = None
    skipped = running_lines(pages)
    for page_number, page in enumerate(pages, 1):
        for raw in page.splitlines():
            stripped = raw.strip()
            if stripped in skipped or PAGE_NUMBER.match(stripped) or GAZETTE_PAGE_TAG.match(stripped):
                continue
            line = clean_line(raw)
            if line is None:
                continue
            heading = heading_of(line)
            if heading:
                if current and current["text"]:
                    clauses.append(current)
                current = {"ref": heading["ref"], "page_start": page_number, "page_end": page_number, "text": ""}
                current = peel_sub_clauses(current, (heading["text"] or "").strip(), page_number, clauses)
            elif current:
                current = peel_sub_clauses(current, line, page_number, clauses)
    if current and current["text"]:
        clauses.append(current)
    clauses = cap_length(merge_tiny(drop_form_fields(clauses)))
    unique_refs(clauses)
    return clauses
