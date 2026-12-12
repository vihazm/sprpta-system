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


def test_amounts_are_not_read_as_clause_numbers_and_stay_with_their_row():
    pages = ["1.\t\nApplication fee for a permit\t\n1,000.00\n2.\t\nLicence fee on a road permit\t\n6000.00\n3.\nSurcharge\n9000.00"]
    assert split_clauses(pages) == [
        {"ref": "1", "page_start": 1, "page_end": 1, "text": "Application fee for a permit 1,000.00"},
        {"ref": "2", "page_start": 1, "page_end": 1, "text": "Licence fee on a road permit 6000.00"},
        {"ref": "3", "page_start": 1, "page_end": 1, "text": "Surcharge 9000.00"},
    ]


def test_a_row_number_with_a_comma_starts_a_clause_but_an_amount_does_not():
    pages = ["7. Special tour licence fee 300.00\n8, Temporary licence (one day) 100.00\n9, Duplicate copy 1,000.00"]
    clauses = split_clauses(pages)
    assert [clause["ref"] for clause in clauses] == ["7", "8", "9"]
    assert clauses[1]["text"] == "Temporary licence (one day) 100.00" and clauses[2]["text"] == "Duplicate copy 1,000.00"
    alone = split_clauses(["7.\nSpecial tour licence\n300.00\n8,\nTemporary licence (one day)\n100.00"])
    assert [(c["ref"], c["text"]) for c in alone] == [("7", "Special tour licence 300.00"),
                                                      ("8", "Temporary licence (one day) 100.00")]


def test_dotted_numbers_and_numbers_without_a_space_start_clauses():
    pages = ["2.1 The Authority shall act.\n2.2 It may refuse.\n3.1\nThe permit holder shall comply.\n9.In the instances where"]
    assert [clause["ref"] for clause in split_clauses(pages)] == ["2.1", "2.2", "3.1", "9"]


def test_gazette_page_tags_unreadable_marks_and_old_font_lines_are_dropped():
    pages = ["4A\nIV (w) jeks m%cd;dka;s%l iudcjd\n1. These orders are named as �The orders�.\n. ������\n"
             "Fill in No.: ..........."]
    assert split_clauses(pages) == [
        {"ref": "1", "page_start": 1, "page_end": 1, "text": 'These orders are named as "The orders". Fill in No.:'},
    ]


def test_a_leftover_number_joins_the_clause_before_it_and_repeated_references_become_unique():
    pages = ["1. First rule is long enough.\n2. Second rule is long enough.\n3. 00", "2. Another clause on page two."]
    clauses = split_clauses(pages)
    assert [clause["ref"] for clause in clauses] == ["1", "2", "2 (page 2)"]
    assert clauses[1]["text"] == "Second rule is long enough. 3 00"


def test_a_very_long_clause_is_cut_at_a_sentence_so_that_the_review_accepts_it():
    parts = split_clauses(["1. " + "The operator shall keep the register up to date. " * 300])
    assert len(parts) >= 3 and [part["ref"] for part in parts][:2] == ["1", "1 (part 2)"]
    assert all(len(part["text"]) <= 6000 for part in parts) and parts[0]["text"].endswith("date.")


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
        assert {item["version_id"] for item in before} == set(versions[:-1])
        assert client.post(version + "/activate?approval_confirmed=true").status_code == 200

    matches = client.post(path + "/retrieval-demo", json=query).json()["clauses"]
    # The threshold is loose (the model decides later), so the other clause may follow; the right one comes first.
    assert (matches[0]["version_label"], matches[0]["page_start"], matches[0]["clause_text"]) == ("v2", 2, clause["text"])
    assert {item["version_label"] for item in matches} == {"v2"}
    ticket_query = {"complaint": "කොන්දොස්තර ගාස්තුව ගත්තා. ටිකට් එකක් දුන්නේ නැහැ."}
    ticket_matches = client.post(path + "/retrieval-demo", json=ticket_query).json()["clauses"]
    assert (ticket_matches[0]["ref"], ticket_matches[0]["page_start"]) == ("DEMO-01", 1)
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


def test_a_list_run_into_one_line_is_split_at_its_next_sub_numbers_but_an_amount_is_not():
    pages = ["6. Duties of the conductor: 6,1 Keep the licence. 6.2 { Issue a ticket. 6.4 Charge the approved fare, "
             "never more than Rs. 6.50 per km.\n7. Passengers: 7.1 Buy a ticket."]
    clauses = split_clauses(pages)
    assert [clause["ref"] for clause in clauses] == ["6", "6.1", "6.2", "6.4", "7", "7.1"]
    assert clauses[3]["text"] == "Charge the approved fare, never more than Rs. 6.50 per km."


def test_blank_application_form_fields_are_dropped():
    pages = ["1. Applicant\n1.1 Name in full :\n1.2 Address :\n2. The permit holder shall display the label."]
    assert [clause["ref"] for clause in split_clauses(pages)] == ["1", "2"]


def test_a_fee_repeated_in_the_middle_of_many_pages_stays_with_its_row():
    row = "5. Smoking while running the omnibus\ni. Fee for the first time\n1000.00\nabove offence for the first time\n"
    filler = "".join(f"Line {number} of the ordinary text on this page.\n" for number in range(4))
    pages = [f"Gazette header\n{filler}{row}ii. Fee for the second time\n3000.00\n{filler}Gazette footer" for _ in range(3)]
    clauses = split_clauses(pages)
    first = next(clause for clause in clauses if clause["ref"].startswith("5"))
    assert "1000.00 above offence for the first time" in first["text"] and "3000.00" in first["text"]
    assert all("Gazette header" not in clause["text"] and "Gazette footer" not in clause["text"] for clause in clauses)
