"""Find numbered clauses and preserve page ranges for the local AI1 preview."""
import re
from collections import Counter

CLAUSE_START = re.compile(
    r"^\s*(?P<ref>DEMO-\d+|(?:Clause|Section|වගන්තිය)\s+\d+(?:\.\d+)*|\d+(?:\.\d+)*)"
    r"(?:[.):]|\s+-)\s*(?P<text>.*)$",
    re.IGNORECASE,
)
PAGE_NUMBER = re.compile(r"^(?:page\s*)?\d+(?:\s*(?:of|/)\s*\d+)?$", re.IGNORECASE)


def running_lines(pages: list[str]) -> set[str]:
    """Lines repeated on at least half of the pages (page headers and footers). They never belong to a clause."""
    if len(pages) < 2:
        return set()
    counts = Counter(line for page in pages for line in {raw.strip() for raw in page.splitlines() if raw.strip()})
    return {line for line, seen in counts.items() if seen >= 2 and seen >= len(pages) / 2}


def split_clauses(pages: list[str]) -> list[dict]:
    clauses = []
    current = None
    skipped = running_lines(pages)
    for page_number, page in enumerate(pages, 1):
        for line in page.splitlines():
            if line.strip() in skipped or PAGE_NUMBER.match(line.strip()):
                continue
            heading = CLAUSE_START.match(line)
            if heading:
                if current and current["text"]:
                    clauses.append(current)
                current = {
                    "ref": heading["ref"],
                    "page_start": page_number,
                    "page_end": page_number,
                    "text": heading["text"].strip(),
                }
            elif current and line.strip():
                current["text"] = f"{current['text']} {line.strip()}".strip()
                current["page_end"] = page_number
    if current and current["text"]:
        clauses.append(current)
    return clauses
