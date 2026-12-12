"""Check how well retrieval separates relevant from unrelated complaints, with the configured embedding model.

Run from backend (needs Ollama, no database):  python -m app.scripts.evaluate_rag
Add your own fictional clauses and complaints below to see how the similarity threshold (AI_MIN_SIMILARITY) behaves.
"""

import math

from app.core.config import settings
from app.services import ai_adapter, policy_rag

CLAUSES = {
    "ticket": "The conductor must issue a ticket after collecting the fare.",
    "route": "The bus must display its route number at the front.",
    "fare": "Passengers must not be charged more than the approved fare.",
    "stop": "The driver must stop at every designated bus stand when passengers signal.",
}
# (complaint, the clause it should find, or None when no clause applies)
COMPLAINTS = [
    ("The conductor took my money but gave no ticket.", "ticket"),
    ("කොන්දොස්තර ගාස්තුව ගත්තා. ටිකට් එකක් දුන්නේ නැහැ.", "ticket"),
    ("The bus had no route number on its front.", "route"),
    ("බස් රථයේ මාර්ග අංකය පෙන්වා තිබුණේ නැහැ.", "route"),
    ("I was charged 200 rupees for a 120 rupee ticket.", "fare"),
    ("The bus did not stop at the stand even though I rang the bell.", "stop"),
    ("The driver drove past our stop.", "stop"),
    ("I left my umbrella behind.", None),
    ("මගේ කුඩය බස් රථයේ අමතක වුණා.", None),
    ("The driver was rude and shouted at passengers.", None),
    ("The bus was dirty and smelled bad.", None),
    ("The bus arrived 40 minutes late.", None),
]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))


def main() -> None:
    names = list(CLAUSES)
    clause_vectors = ai_adapter.embed([CLAUSES[name] for name in names])
    complaint_vectors = ai_adapter.embed([text for text, _ in COMPLAINTS])
    rows = []
    for (text, expected), vector in zip(COMPLAINTS, complaint_vectors):
        ranked = sorted(((cosine(vector, c), n) for c, n in zip(clause_vectors, names)), reverse=True)
        rows.append((text, expected, ranked))
        score, best = ranked[0]
        print(f"{score:5.2f}  best={best:<7} expected={expected or '-':<7} {text}")

    limit = policy_rag.CLAUSE_LIMIT
    print(f"\nmodel={settings.ai_embedding_model}  current threshold={settings.ai_min_similarity}  clauses kept={limit}")
    print("threshold  right clause in top results  unrelated passed to the model")
    relevant = [row for row in rows if row[1]]
    for threshold in (0.50, 0.55, 0.60, 0.65, 0.70, 0.75):
        kept = lambda ranked: [name for score, name in ranked[:limit] if score >= threshold]
        found = sum(1 for _, expected, ranked in relevant if expected in kept(ranked))
        unrelated = sum(1 for _, expected, ranked in rows if expected is None and kept(ranked))
        print(f"{threshold:>9.2f}  {found:>8}/{len(relevant):<19} {unrelated:>6}/{len(rows) - len(relevant)}")


if __name__ == "__main__":
    main()
