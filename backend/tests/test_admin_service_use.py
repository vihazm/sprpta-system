"""The AI and messaging figures on System health and the dashboard."""

import httpx
import pytest

from app.core.roles import UserRole
from app.services import ai_adapter
from tests.conftest import make_user, sign_in


def test_ai_requests_are_recorded_and_counted(client, db, monkeypatch):
    make_user(db, "boss@sprpta.test", UserRole.ADMIN)
    sign_in(client, "boss@sprpta.test")
    empty = client.get("/api/admin/system-health").json()
    assert empty["ai"] == {"requests": 0, "timeouts": 0, "failed": 0, "average_ms": None}
    assert empty["messaging"]["sent"] == 0

    def slow(*args, **kwargs):
        raise httpx.ReadTimeout("slow")

    def down(*args, **kwargs):
        raise httpx.ConnectError("down")

    for stand_in, error in ((slow, ai_adapter.AiTimeout), (down, ai_adapter.AiUnavailable)):
        monkeypatch.setattr(ai_adapter.httpx, "post", stand_in)
        with pytest.raises(error):
            ai_adapter.embed(["text"])

    ai = client.get("/api/admin/system-health").json()["ai"]
    assert (ai["requests"], ai["timeouts"], ai["failed"]) == (2, 1, 1)
    assert client.get("/api/admin/dashboard").json()["ai"]["requests"] == 2
