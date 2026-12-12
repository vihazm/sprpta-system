"""Measure whether the AI cites the right clause of the REAL policy PDFs for realistic complaints.

Run from backend (needs Ollama with the embedding and chat models; no database is touched):
    python -m app.scripts.evaluate_policies "C:/path/to/policy-pdfs" [--no-llm] [--cache embeddings.json] [--report report.md]

The PDFs are named "<number>.<title>.pdf" (1 to 10). Each PDF is split with the same splitter the admin upload uses, the
clauses are embedded with the configured model and ranked by cosine similarity, exactly as policy_rag.find_clauses does
(threshold AI_MIN_SIMILARITY, top CLAUSE_LIMIT). Unless --no-llm is given, the chat model then writes a suggestion with
policy_rag.write_suggestion and we look at the clauses it cites.

A complaint is "right" when a clause of an accepted document contains the expected wording. Judging by wording and not by
clause number keeps the check valid when the splitter numbers a table row differently. Misses are printed in full, so a
human can tell a real miss from a pattern that was too strict.
"""

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import numpy
import pymupdf

from app.core.config import settings
from app.api.routes.admin_local_policy_versions import embedding_text
from app.services import ai_adapter, policy_rag
from app.services.local_policy_reader import split_clauses

# (complaint, documents that may answer it, wording a right clause contains). No documents = no clause should apply.
# Documents: 2 Statute 1996, 3 offences and fees 2024, 4 permit fees 2023, 5 fees 2015, 6 three-wheelers 2012,
# 7 fees 2009, 8 rules 2007, 9 driver and conductor regulations 2003, 10 regulations 1998.
COMPLAINTS = [
    ("The conductor took my fare but did not give me a ticket.", {9, 10}, r"ticket"),
    ("කොන්දොස්තර ගාස්තුව ගත්තා. ටිකට් එකක් දුන්නේ නැහැ.", {9, 10}, r"ticket"),
    ("The conductor charged me 200 rupees for a fare that should have been 120.", {10}, r"approved fare"),
    ("කොන්දොස්තර අනුමත ගාස්තුවට වඩා වැඩි මුදලක් අය කළා.", {10}, r"approved fare"),
    ("Passengers were hanging on the footboard of the moving bus and the conductor allowed it.", {3, 9, 10}, r"foot-?board"),
    ("බස් එකේ පාපුවරුවේ එල්ලිලා මගීන් ගියා, කොන්දොස්තර වළක්වලා නැහැ.", {3, 9, 10}, r"foot-?board"),
    ("The bus was so crowded, far more people than the bus is allowed to carry.", {3, 10}, r"approved number of passengers|more than the approved"),
    ("අනුමත මගී සංඛ්‍යාවට වඩා වැඩි ගණනක් බස් රථයේ ගෙන ගියා.", {3, 10}, r"approved number of passengers|more than the approved"),
    ("The driver was talking on his mobile phone while driving the bus.", {3}, r"mobile telephone"),
    ("The driver drove recklessly and overtook dangerously on a bend.", {3, 9, 10}, r"dangerous|reckless"),
    ("The bus did not run according to the time table and skipped its trip.", {3, 8, 9, 10}, r"time ?table"),
    ("බස් රථය කාලසටහනට අනුව ධාවනය කළේ නැහැ.", {3, 8, 9, 10}, r"time ?table"),
    ("The conductor was smoking inside the bus.", {3, 9, 10}, r"smok"),
    ("The radio in the bus was playing at a very loud volume.", {3}, r"radio|80 ?dB"),
    ("The bus had no destination board at the front.", {3, 9, 10}, r"destination"),
    ("There was no fare table displayed in the bus.", {3, 10}, r"fare table|bus fare"),
    ("The bell in the bus was not working so we could not ask the driver to stop.", {3}, r"bell"),
    ("Nobody gave up the reserved seat for a pregnant woman and the conductor did not ask them to.", {9, 10}, r"pregn"),
    ("ගර්භණී මවකට වෙන්කළ ආසනය ලබා දුන්නේ නැහැ.", {9, 10}, r"pregn"),
    ("The driver seemed to be drunk and smelled of alcohol.", {6, 9, 10}, r"alcohol|liquor"),
    ("The bus picked up and dropped passengers at an unauthorised place in the middle of the road.", {9, 10}, r"unauthori[sz]ed places"),
    ("Touts were shouting and pulling passengers into buses at the bus stand.", {8, 9, 10}, r"shout|tout"),
    ("The driver asked me for money to let me take a seat.", {3, 9, 10}, r"bribe|gratification"),
    ("The driver and the conductor were not wearing uniforms.", {3, 9}, r"uniform"),
    ("The bus was very dirty and nobody cleaned it.", {9}, r"cleanliness|clean"),
    ("There was an accident and the injured passengers were not taken to the hospital.", {6, 9, 10}, r"hospital"),
    ("The three-wheeler took more passengers than it is permitted to carry.", {6}, r"exceed the number of passengers|number of passengers"),
    ("The three-wheeler driver would not use the taxi meter and asked for a higher price.", {6}, r"[Mm]eter"),
    ("What is the fee for a duplicate of the permit label of a bus?", {4, 5, 7}, r"label"),
    ("What does a one-day temporary licence cost?", {4, 5, 7}, r"emporary"),
    ("An operator was late paying the monthly service charges. What surcharge applies?", {4, 5, 7}, r"[Dd]elay|[Ss]urcharge"),
    ("A bus was running on the route without a valid route permit.", {2, 3, 10}, r"permit"),
    ("I left my umbrella on the bus.", set(), ""),
    ("මගේ කුඩය බස් රථයේ අමතක වුණා.", set(), ""),
    ("The road near my house is full of potholes.", set(), ""),
    ("The air conditioning in the bus was too cold.", set(), ""),
    ("I could not find a seat to sit and my phone fell on the floor.", set(), ""),
]


def load_clauses(folder: Path) -> list[dict]:
    clauses = []
    for path in sorted(folder.glob("*.pdf")):
        number = re.match(r"(\d+)\.", path.name)
        if not number:
            continue
        with pymupdf.open(path) as pdf:
            pages = [page.get_text() for page in pdf]
        for clause in split_clauses(pages):
            clauses.append({"doc": int(number.group(1)), "document_key": re.sub(r"\s+", " ", path.stem.split(".", 1)[1]).strip(),
                            "ref": clause["ref"], "page_start": clause["page_start"],
                            "clause_text": clause["text"]})
    return clauses


def embed_all(texts: list[str], cache: Path | None) -> numpy.ndarray:
    key = hashlib.sha256(("\n".join(texts) + settings.ai_embedding_model).encode()).hexdigest()
    if cache and cache.exists():
        saved = json.loads(cache.read_text(encoding="utf-8"))
        if saved["key"] == key:
            return numpy.array(saved["vectors"])
    vectors = []
    for start in range(0, len(texts), 16):
        vectors += ai_adapter.embed(texts[start:start + 16], time.monotonic() + 300)
    if cache:
        cache.write_text(json.dumps({"key": key, "vectors": vectors}), encoding="utf-8")
    return numpy.array(vectors)


def unit(matrix: numpy.ndarray) -> numpy.ndarray:
    return matrix / numpy.linalg.norm(matrix, axis=-1, keepdims=True)


def is_right(clause: dict, documents: set[int], pattern: str) -> bool:
    return clause["doc"] in documents and re.search(pattern, clause["clause_text"], re.IGNORECASE) is not None


def short(clause: dict) -> str:
    return f"doc {clause['doc']} [{clause['ref']}] p{clause['page_start']}: {clause['clause_text'][:110]}"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--no-llm", action="store_true", help="measure retrieval only")
    parser.add_argument("--cache", type=Path, help="file that keeps the clause embeddings between runs")
    parser.add_argument("--no-title", action="store_true", help="embed the clause text alone, without the document name")
    parser.add_argument("--no-rerank", action="store_true", help="keep the meaning order, without the keyword re-order")
    parser.add_argument("--report", type=Path, help="write the per-complaint result as Markdown")
    args = parser.parse_args()

    clauses = load_clauses(args.folder)
    print(f"{len(clauses)} clauses from {len({c['doc'] for c in clauses})} documents; "
          f"model={settings.ai_embedding_model} chat={settings.ai_chat_model} "
          f"threshold={settings.ai_min_similarity} top={policy_rag.CLAUSE_LIMIT}")
    texts = [c["clause_text"] if args.no_title else embedding_text(c["document_key"], c["clause_text"]) for c in clauses]
    clause_vectors = unit(embed_all(texts, args.cache))
    complaint_vectors = unit(numpy.array(ai_adapter.embed([c[0] for c in COMPLAINTS], time.monotonic() + 300)))

    totals = {"asked": 0, "top1": 0, "top3": 0, "cited_right": 0, "cited_only_wrong": 0, "no_cite": 0,
              "missed_but_present": 0, "missed_absent": 0, "neg": 0, "neg_retrieved": 0, "neg_cited": 0}
    lines = ["| # | Complaint | Result | Best clause |", "|---|---|---|---|"]
    for number, ((complaint, documents, pattern), vector) in enumerate(zip(COMPLAINTS, complaint_vectors), 1):
        scores = clause_vectors @ vector
        order = [i for i in numpy.argsort(-scores) if scores[i] >= settings.ai_min_similarity][:policy_rag.CANDIDATES]
        found = [{**clauses[i], "similarity": float(scores[i])} for i in order]
        found = (found if args.no_rerank else policy_rag.rerank(complaint, found))[:policy_rag.CLAUSE_LIMIT]
        # the same ranking without the threshold, to show how close a missed clause was
        best_overall = [clauses[i] for i in numpy.argsort(-scores)[:3]]
        cited: list[dict] = []
        suggestion = ""
        if found and not args.no_llm:
            try:
                suggestion, indexes = policy_rag.write_suggestion(complaint, found, time.monotonic() + 180)
                cited = [found[i] for i in indexes]
            except ai_adapter.AiUnavailable as exc:
                suggestion = f"(model failed: {exc})"
        if not documents:
            totals["neg"] += 1
            totals["neg_retrieved"] += bool(found)
            totals["neg_cited"] += bool(cited)
            result = "OK, nothing cited" if not cited else "FALSE POSITIVE"
            if args.no_llm:
                result = "OK, nothing retrieved" if not found else "passed threshold"
        else:
            totals["asked"] += 1
            totals["top1"] += bool(found) and is_right(found[0], documents, pattern)
            hit3 = any(is_right(c, documents, pattern) for c in found)
            totals["top3"] += hit3
            if args.no_llm:
                result = "retrieved" if hit3 else "MISSED"
            elif any(is_right(c, documents, pattern) for c in cited):
                totals["cited_right"] += 1
                result = "cited right clause"
            elif cited:
                totals["cited_only_wrong"] += 1
                result = "CITED OTHER CLAUSE"
            else:
                totals["no_cite"] += 1
                result = "retrieved, none cited" if hit3 else "MISSED"
        shown = (cited or found or best_overall)[0]
        print(f"\n{number:>2}. {result:<22} {complaint}")
        for clause in cited or found or []:
            mark = "*" if is_right(clause, documents, pattern) else " "
            print(f"      {mark} {clause.get('similarity', 0):.2f} {short(clause)}")
        if not found:
            print(f"      (nothing above threshold; closest: {short(best_overall[0])})")
        if documents and not any(is_right(c, documents, pattern) for c in found):
            ranking = list(numpy.argsort(-scores))
            right = [rank for rank, i in enumerate(ranking, 1) if is_right(clauses[i], documents, pattern)]
            if right:
                i = ranking[right[0] - 1]
                print(f"      right clause exists: rank {right[0]} of {len(clauses)}, similarity {scores[i]:.2f}: "
                      f"{short(clauses[i])}")
                totals["missed_but_present"] += 1
            else:
                print("      no clause of the accepted documents contains that wording (the clause was lost or never "
                      "split out, or the pattern is too strict)")
                totals["missed_absent"] += 1
        if suggestion:
            print(f"      suggestion: {suggestion[:200]}")
        lines.append(f"| {number} | {complaint} | {result} | {short(shown)[:120].replace('|', '/')} |")

    asked, neg = totals["asked"], totals["neg"]
    print("\n==== summary ====")
    print(f"complaints with a policy answer: {asked}")
    print(f"  right clause is first retrieved: {totals['top1']}/{asked}")
    print(f"  right clause is in the top {policy_rag.CLAUSE_LIMIT} (retrieval recall): {totals['top3']}/{asked}")
    if not args.no_llm:
        print(f"  the model cited a right clause: {totals['cited_right']}/{asked}")
        print(f"  the model cited only other clauses: {totals['cited_only_wrong']}/{asked}")
        print(f"  the model cited nothing: {totals['no_cite']}/{asked}")
    print(f"  not in the top {policy_rag.CLAUSE_LIMIT}, but a right clause exists in the index: {totals['missed_but_present']}")
    print(f"  not in the top {policy_rag.CLAUSE_LIMIT}, and no indexed clause has the wording: {totals['missed_absent']}")
    print(f"complaints with no policy answer: {neg}")
    print(f"  passed the similarity threshold: {totals['neg_retrieved']}/{neg}")
    if not args.no_llm:
        print(f"  the model still cited a clause (false positive): {totals['neg_cited']}/{neg}")
    if args.report:
        args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
