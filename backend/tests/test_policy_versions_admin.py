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


def test_without_the_policy_tables_every_request_explains_the_setup(client, db):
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
