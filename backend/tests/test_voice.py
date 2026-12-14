"""Voice complaints: consent, validation, no stored audio, an honest 'not set up', and an audited transcription."""

from pathlib import Path

import pytest

from app.core.roles import UserRole
from app.models import AuditLog
from app.services import voice_transcription_service as voice
from tests.conftest import make_user, sign_in

URL = "/api/l1/analysis"
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 40
SPEECH = "Bus ND-7782 conductor was rude on 2026-12-10."
seen: list[Path] = []


@pytest.fixture
def ready(monkeypatch, db, client):
    """Speech recognition replaced by a fake: the model itself is not on this machine."""
    monkeypatch.setattr(voice, "available", lambda: True)
    make_user(db, "office@sprpta.test", UserRole.L1, full_name="Office Staff")
    sign_in(client, "office@sprpta.test")
    seen.clear()

    def fake(path):
        seen.append(path)
        assert path.read_bytes() == WAV
        return voice.Transcript(text=SPEECH, language="en", duration=42.0)

    monkeypatch.setattr(voice, "run_model", fake)


def send(client, data=WAV, consent="true", name="call.wav"):
    return client.post(f"{URL}/voice", files={"file": (name, data, "audio/wav")}, data={"consent": consent})


def test_a_consented_recording_becomes_a_checked_transcript_and_is_deleted(client, db, ready):
    body = send(client).json()
    assert body["transcript"] == SPEECH and body["language"] == "en" and body["duration_seconds"] == 42.0
    assert "mishear" in body["warnings"][0] and body["analysis"]["text"]
    assert seen and not seen[0].exists() and not seen[0].parent.exists()  # the recording is gone
    row = db.query(AuditLog).filter_by(action="voice.transcribe").one()
    assert row.details["consent"] is True and SPEECH not in str(row.details)  # no words, no audio in the log


def test_consent_is_required_before_anything_is_read(client, ready):
    r = send(client, consent="false")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "consent_required" and not seen
    assert client.post(f"{URL}/voice", files={"file": ("a.wav", WAV, "audio/wav")}).status_code == 422


@pytest.mark.parametrize("data,status,code", [
    (b"", 422, "empty_audio"), (b"not audio at all", 415, "audio_type"), (b"MZ\x90\x00" + b"\x00" * 30, 415, "audio_type"),
])
def test_bad_files_are_refused_by_their_content(client, ready, data, status, code):
    r = send(client, data=data, name="call.mp3")
    assert r.status_code == status and r.json()["detail"]["code"] == code


def test_a_large_file_is_refused(client, ready, monkeypatch):
    monkeypatch.setattr(voice, "MAX_AUDIO_BYTES", 10)
    assert send(client).status_code == 413


def test_without_the_model_it_says_so_instead_of_pretending(client, db, monkeypatch):
    make_user(db, "office@sprpta.test", UserRole.L1, full_name="Office Staff")
    sign_in(client, "office@sprpta.test")
    monkeypatch.setattr(voice, "available", lambda: False)
    r = send(client)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "voice_unavailable"
    assert client.get(f"{URL}/status").json()["capabilities"]["voice_transcription"] == "not_configured"


def test_too_long_silent_and_unknown_language_are_handled(client, ready, monkeypatch):
    def result(text, language, duration):
        monkeypatch.setattr(voice, "run_model", lambda p: voice.Transcript(text=text, language=language, duration=duration))

    result(SPEECH, "en", voice.MAX_SECONDS + 1)
    assert send(client).json()["detail"]["code"] == "audio_too_long"
    result("", "en", 5.0)
    assert send(client).json()["detail"]["code"] == "no_speech"
    result(SPEECH, "fr", 5.0)
    assert any("not recognised" in w for w in send(client).json()["warnings"])


def test_a_failed_reading_still_removes_the_recording(client, ready, monkeypatch):
    from app.services.complaint_intake_service import ComplaintError

    def boom(path):
        seen.append(path)
        raise ComplaintError(422, "voice_unreadable", "x")

    monkeypatch.setattr(voice, "run_model", boom)
    assert send(client).status_code == 422 and not seen[0].parent.exists()


def test_only_level_one_may_use_it(client, ready):
    client.post("/api/auth/logout")
    assert send(client).status_code == 401
