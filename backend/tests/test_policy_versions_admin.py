"""Policy documents (development prototype): the setup check and the audit trail.

The embedding model is replaced by a stand-in, so these tests need pgvector but not Ollama.
"""

from pathlib import Path

from sqlalchemy import select

from app.core.roles import UserRole
from app.models import AuditLog
from app.services import ai_adapter
from tests.conftest import make_user, sign_in

PATH = "/api/admin/local-policy-versions"
PDF = (Path(__file__).with_name("fixtures") / "sample_regulations_sinhala.pdf").read_bytes()


def signed_in_admin(db, client):
    make_user(db, "policy-admin@sprpta.test", UserRole.ADMIN)
    assert sign_in(client, "policy-admin@sprpta.test").status_code == 200


def fake_embed(texts, deadline=None):
    return [[1.0] + [0.0] * 1023 for _ in texts]


def upload(client, label="v1"):
    response = client.post(PATH, data={"document_key": "audit-test", "version_label": label},
                           files={"file": ("policy.pdf", PDF, "application/pdf")})
    assert response.status_code == 201, response.text
    return response.json()


def test_without_the_policy_tables_every_request_explains_the_setup(client, db, no_ai_tables):
    signed_in_admin(db, client)
    for response in (
        client.get(PATH),
        client.post(PATH, data={"document_key": "k", "version_label": "v"},
                    files={"file": ("policy.pdf", PDF, "application/pdf")}),
        client.post(PATH + "/retrieval-demo", json={"complaint": "x"}),
    ):
        assert response.status_code == 409, response.text
        detail = response.json()["detail"]
        assert detail["code"] == "ai_tables_missing"
        assert "setup_ai1_local.sql" in detail["message"]


def test_the_setup_check_does_not_open_the_page_to_other_roles(client, db):
    make_user(db, "office@sprpta.test", UserRole.L1)
    sign_in(client, "office@sprpta.test")
    assert client.get(PATH).status_code == 403


def test_every_change_to_a_policy_version_is_audited(client, db, ai_tables, monkeypatch):
    monkeypatch.setattr(ai_adapter, "embed", fake_embed)
    signed_in_admin(db, client)
    first = upload(client, "v1")["version_id"]
    clauses = [{"ref": "DEMO-01", "page_start": 1, "page_end": 1, "text": "First rule."}]
    assert client.put(f"{PATH}/{first}/review", json={"clauses": clauses}).status_code == 200
    assert client.post(f"{PATH}/{first}/index").status_code == 200
    assert client.post(f"{PATH}/{first}/activate?approval_confirmed=true").status_code == 200
    second = upload(client, "v2")["version_id"]
    client.put(f"{PATH}/{second}/review", json={"clauses": clauses})
    client.post(f"{PATH}/{second}/index")
    assert client.post(f"{PATH}/{second}/activate?approval_confirmed=true").status_code == 200
    assert client.post(f"{PATH}/{second}/retire").status_code == 200

    rows = db.scalars(select(AuditLog).where(AuditLog.entity_type == "rag_local_versions").order_by(AuditLog.id)).all()
    assert [(r.action, r.entity_id) for r in rows] == [
        ("policy_version.upload", first),
        ("policy_version.review", first),
        ("policy_version.index", first),
        ("policy_version.activate", first),
        ("policy_version.upload", second),
        ("policy_version.review", second),
        ("policy_version.index", second),
        ("policy_version.activate", second),
        ("policy_version.retire", second),
    ]
    assert all(r.actor_role == "admin" and r.actor_user_id is not None for r in rows)
    assert rows[0].details["document_key"] == "audit-test" and rows[0].details["pages"] == 2
    assert rows[7].details["retired"] == [first]  # activating v2 retired v1, and the entry says so


def test_a_failed_index_is_audited_with_its_reason(client, db, ai_tables, monkeypatch):
    def down(texts, deadline=None):
        raise ai_adapter.AiUnavailable("Model service unavailable")

    monkeypatch.setattr(ai_adapter, "embed", down)
    signed_in_admin(db, client)
    version = upload(client)["version_id"]
    client.put(f"{PATH}/{version}/review", json={"clauses": [
        {"ref": "DEMO-01", "page_start": 1, "page_end": 1, "text": "First rule."},
    ]})
    assert client.post(f"{PATH}/{version}/index").status_code == 503
    row = db.scalars(select(AuditLog).where(AuditLog.action == "policy_version.index_failed")).one()
    assert row.entity_id == version and row.details["reason"] == "Model service unavailable"


def test_version_ids_out_of_range_are_refused(client, db, ai_tables):
    signed_in_admin(db, client)
    assert client.get(f"{PATH}/0/source").status_code == 422
    assert client.get(f"{PATH}/99999999999999999999/source").status_code == 422


def pdf_with_pages(count):
    import pymupdf

    with pymupdf.open() as document:
        for number in range(count):
            document.new_page().insert_text((72, 72), f"DEMO-{number + 1:02d}: Rule number {number + 1}.")
        return document.tobytes()


def test_a_policy_may_have_up_to_35_pages(client, db, ai_tables):
    signed_in_admin(db, client)
    for count, expected in ((35, 201), (36, 422)):
        response = client.post(PATH, data={"document_key": f"pages-{count}", "version_label": "v1"},
                               files={"file": ("policy.pdf", pdf_with_pages(count), "application/pdf")})
        assert response.status_code == expected, response.text
    assert "35" in response.json()["detail"]["message"]


def test_a_version_can_be_renamed_in_any_status(client, db, ai_tables, monkeypatch):
    monkeypatch.setattr(ai_adapter, "embed", fake_embed)
    signed_in_admin(db, client)
    first = upload(client, "v1")["version_id"]
    second = upload(client, "v2")["version_id"]
    clauses = [{"ref": "DEMO-01", "page_start": 1, "page_end": 1, "text": "First rule."}]
    client.put(f"{PATH}/{first}/review", json={"clauses": clauses})
    client.post(f"{PATH}/{first}/index")
    assert client.post(f"{PATH}/{first}/activate?approval_confirmed=true").status_code == 200

    renamed = client.put(f"{PATH}/{first}/rename", json={"document_key": "fare-rules", "version_label": " 2026 "})
    assert renamed.status_code == 200 and renamed.json()["version_label"] == "2026"
    listed = {v["id"]: v for v in client.get(PATH).json()["versions"]}
    assert (listed[first]["document_key"], listed[first]["status"]) == ("fare-rules", "active")
    # A draft can take the name of nothing else, and a second active version per document is still impossible.
    assert client.put(f"{PATH}/{second}/rename", json={"document_key": "fare-rules", "version_label": "2026"}).status_code == 409
    assert client.put(f"{PATH}/{second}/rename", json={"document_key": "fare-rules", "version_label": "2027"}).status_code == 200
    assert client.put(f"{PATH}/{second}/rename", json={"document_key": " ", "version_label": "x"}).status_code == 422
    assert client.put(f"{PATH}/99999/rename", json={"document_key": "a", "version_label": "b"}).status_code == 404
    row = db.scalars(select(AuditLog).where(AuditLog.action == "policy_version.rename")
                     .where(AuditLog.entity_id == first)).one()
    assert row.details["old_document_key"] == "audit-test" and row.details["document_key"] == "fare-rules"


def test_a_policy_pdf_may_be_up_to_10_mib(client, db, ai_tables):
    signed_in_admin(db, client)
    padded = PDF + b"\n%" + b"x" * (6 * 1024 * 1024)  # over the old 5 MiB limit, still a readable PDF
    too_big = PDF + b"\n%" + b"x" * (10 * 1024 * 1024)
    ok = client.post(PATH, data={"document_key": "big", "version_label": "v1"}, files={"file": ("a.pdf", padded, "application/pdf")})
    assert ok.status_code == 201, ok.text
    refused = client.post(PATH, data={"document_key": "big", "version_label": "v2"}, files={"file": ("b.pdf", too_big, "application/pdf")})
    assert refused.status_code == 413 and "10 MiB" in refused.json()["detail"]["message"]


def test_a_review_may_keep_up_to_400_clauses(client, db, ai_tables):
    signed_in_admin(db, client)
    version = upload(client)["version_id"]
    clause = {"ref": "DEMO-01", "page_start": 1, "page_end": 1, "text": "Rule."}
    assert client.put(f"{PATH}/{version}/review", json={"clauses": [clause] * 400}).status_code == 200
    assert client.put(f"{PATH}/{version}/review", json={"clauses": [clause] * 401}).status_code == 422


def test_the_dashboard_counts_policy_versions(client, db, ai_tables, monkeypatch):
    monkeypatch.setattr(ai_adapter, "embed", fake_embed)
    signed_in_admin(db, client)
    clauses = [{"ref": "DEMO-01", "page_start": 1, "page_end": 1, "text": "First rule."}]
    active = upload(client, "v1")["version_id"]
    client.put(f"{PATH}/{active}/review", json={"clauses": clauses})
    client.post(f"{PATH}/{active}/index")
    client.post(f"{PATH}/{active}/activate?approval_confirmed=true")
    upload(client, "v2")

    assert client.get("/api/admin/dashboard").json()["policy"] == {
        "active_versions": 1, "clauses": 1, "drafts_waiting": 1, "failed_scans": 0,
    }


def test_the_dashboard_still_loads_without_the_policy_tables(client, db, no_ai_tables):
    signed_in_admin(db, client)
    assert client.get("/api/admin/dashboard").json()["policy"] is None
