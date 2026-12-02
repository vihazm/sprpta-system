"""Find numbered clauses and preserve page ranges for the local AI1 preview."""
import re

CLAUSE_START = re.compile(
    r"^\s*(?P<ref>DEMO-\d+|(?:Clause|Section|වගන්තිය)\s+\d+(?:\.\d+)*|\d+(?:\.\d+)*)"
    r"(?:[.):]|\s+-)\s*(?P<text>.*)$",
    re.IGNORECASE,
)


def split_clauses(pages: list[str]) -> list[dict]:
    clauses = []
    current = None
    for page_number, page in enumerate(pages, 1):
        for line in page.splitlines():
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
