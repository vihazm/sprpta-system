import os
from pathlib import Path

import pymupdf
from sqlalchemy import text

from app.core.roles import UserRole
from app.services.local_policy_reader import split_clauses
from tests.conftest import make_user, sign_in


def test_clause_parser_keeps_page_ranges():
    assert split_clauses(["Introduction\nClause 1: First line", "continues.\n2. Next clause."]) == [
        {"ref": "Clause 1", "page_start": 1, "page_end": 2, "text": "First line continues."},
        {"ref": "2", "page_start": 2, "page_end": 2, "text": "Next clause."},
    ]


def test_page_headers_and_page_numbers_do_not_join_a_clause():
    pages = [
        "Fictional Sinhala sample\nDEMO-01: First rule.\nPage 1",
        "Fictional Sinhala sample\nDEMO-02: Second rule.\nPage 2",
    ]
    assert split_clauses(pages) == [
        {"ref": "DEMO-01", "page_start": 1, "page_end": 1, "text": "First rule."},
        {"ref": "DEMO-02", "page_start": 2, "page_end": 2, "text": "Second rule."},
    ]
    assert split_clauses(["Only one page\nDEMO-01: Kept."]) == [
        {"ref": "DEMO-01", "page_start": 1, "page_end": 1, "text": "Kept."},
    ]


def test_versioned_policy_review_and_retrieval(client, db, ai_tables):
    path = "/api/admin/local-policy-versions"
    assert client.get(path + "/1/source").status_code == 401
    admin = make_user(db, "ai1-review@sprpta.test", UserRole.ADMIN)
    assert sign_in(client, admin.login).status_code == 200
    original = Path(__file__).with_name("fixtures") / "sample_regulations_sinhala.pdf"
    content = original.read_bytes()
    scanned = bool(os.getenv("TESSDATA_PREFIX"))
    if scanned:
        with pymupdf.open(original) as pdf, pymupdf.open() as scan:
            for page in pdf:
                scan.new_page(width=page.rect.width, height=page.rect.height).insert_image(
                    page.rect, pixmap=page.get_pixmap(dpi=300),
                )
            content = scan.tobytes(garbage=4, deflate=True)

    clause = {"ref": "DEMO-02", "page_start": 2, "page_end": 2,
              "text": "බස් රථයේ මාර්ග අංකය ප්‍රදර්ශනය කළ යුතුය."}
    ticket = {"ref": "DEMO-01", "page_start": 1, "page_end": 1,
              "text": "ගාස්තුව ලබාගත් පසු කොන්දොස්තර මගියාට ටිකට්පතක් නිකුත් කළ යුතුය."}
    query = {"complaint": "බස් රථයේ මාර්ග අංකය පෙන්වා තිබුණේ නැහැ."}

    versions = []
    for label in ("v1", "v2"):
        upload = client.post(path, data={"document_key": "fictional-route", "version_label": label},
                             files={"file": ("policy.pdf", content, "application/pdf")})
        assert upload.status_code == 201, upload.text
        draft = upload.json()
        assert draft["ocr_applied"] is scanned
        assert any(item["ref"] == "DEMO-02" for item in draft["suggested_clauses"]), draft
        version_id = draft["version_id"]
        versions.append(version_id)
        version = f"{path}/{version_id}"
        assert client.get(version + "/source").content == content
        assert client.post(version + "/index").status_code == 409
        assert client.put(version + "/review", json={"clauses": [{**clause, "page_end": 3}]}).status_code == 422
        assert client.put(version + "/review", json={"clauses": [ticket, clause]}).status_code == 200
        assert client.post(version + "/index").status_code == 200
        assert client.post(version + "/activate").status_code == 422
        before = client.post(path + "/retrieval-demo", json=query).json()["clauses"]
        assert [item["version_id"] for item in before] == versions[:-1]
        assert client.post(version + "/activate?approval_confirmed=true").status_code == 200

    matches = client.post(path + "/retrieval-demo", json=query).json()["clauses"]
    assert [(item["version_label"], item["page_start"], item["clause_text"]) for item in matches] == [
        ("v2", 2, clause["text"]),
    ]
    ticket_query = {"complaint": "කොන්දොස්තර ගාස්තුව ගත්තා. ටිකට් එකක් දුන්නේ නැහැ."}
    ticket_matches = client.post(path + "/retrieval-demo", json=ticket_query).json()["clauses"]
    assert [(item["ref"], item["page_start"]) for item in ticket_matches] == [("DEMO-01", 1)]
    unrelated = {"complaint": "I left my umbrella behind."}
    assert client.post(path + "/retrieval-demo", json=unrelated).json()["clauses"] == []
    assert db.execute(text("SELECT status FROM rag_local_versions ORDER BY id")).scalars().all() == [
        "retired", "active",
    ]

    listed = client.get(path).json()["versions"]
    assert [(v["version_label"], v["status"], v["clause_count"]) for v in listed] == [
        ("v2", "active", 2), ("v1", "retired", 2),
    ]
    assert client.post(f"{path}/{versions[1]}/retire").status_code == 200
    assert client.post(f"{path}/{versions[1]}/retire").status_code == 409
    assert client.post(path + "/retrieval-demo", json=query).json()["clauses"] == []
