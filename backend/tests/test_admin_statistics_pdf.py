"""The statistics report as a PDF."""

import pymupdf

from app.core.roles import UserRole
from tests.conftest import make_user, sign_in

PATH = "/api/admin/statistics/pdf"


def text_of(response) -> str:
    with pymupdf.open(stream=response.content, filetype="pdf") as document:
        return "\n".join(page.get_text() for page in document)


def test_the_admin_downloads_a_report_with_every_section(client, db, galle):
    make_user(db, "boss@sprpta.test", UserRole.ADMIN)
    sign_in(client, "boss@sprpta.test")
    response = client.get(PATH, params={"date_from": "2026-01-01", "date_to": "2026-12-31", "area_id": galle.id})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "sprpta-statistics-2026-01-01-to-2026-12-31.pdf" in response.headers["content-disposition"]
    text = text_of(response)
    for part in ("Complaint statistics report", "01 Jan 2026 to 31 Dec 2026", "Galle", "By status", "By medium",
                 "Teams", "Time target: close by", "Overdue now"):
        assert part in text, part


def test_the_report_refuses_a_backwards_period_and_other_roles(client, db):
    make_user(db, "boss@sprpta.test", UserRole.ADMIN)
    sign_in(client, "boss@sprpta.test")
    assert client.get(PATH, params={"date_from": "2026-02-01", "date_to": "2026-01-01"}).status_code == 422
    make_user(db, "office@sprpta.test", UserRole.L1)
    sign_in(client, "office@sprpta.test")
    assert client.get(PATH).status_code == 403
