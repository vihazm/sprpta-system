"""Voice complaints: a recording is turned into text on this server, the officer checks the text, and only then is it read
like any typed complaint.

- Nothing leaves the server: speech recognition is faster-whisper, run locally from a model already on disk
  (`WHISPER_MODEL`, a folder or a model name already downloaded). Nothing is downloaded at request time. When the library
  or the model is missing the service says so and the officer types the complaint instead.
- The officer must confirm the caller agreed to be recorded (`consent`). The recording is written to a temporary folder,
  read once and deleted straight away, even on an error. Only the text the officer then analyses is kept (as the
  complaint's own text), and the audit log records that a transcription happened (size, language, length), not the audio
  or the words.
- A transcript is never trusted: names, numbers and bus plates are often misheard, so it always comes with that warning.
"""

import importlib.util
import os
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from app.services.complaint_intake_service import ComplaintError

MB = 1024 * 1024
MAX_AUDIO_BYTES = 25 * MB
MAX_SECONDS = int(os.environ.get("WHISPER_MAX_SECONDS", "600"))
KNOWN_LANGUAGES = {"si": "Sinhala", "ta": "Tamil", "en": "English"}
LOW_CLARITY = -1.0  # mean log-probability under which parts of the speech were probably unclear

_model = None
_lock = threading.Lock()


@dataclass
class Transcript:
    text: str
    language: str | None
    duration: float | None
    warnings: list[str] = field(default_factory=list)


def audio_kind(data: bytes) -> str | None:
    """The kind of audio file from its first bytes, never from its name or declared type."""
    head = data[:16]
    if head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[:4] == b"OggS":
        return "ogg"
    if head[4:8] == b"ftyp":
        return "m4a"
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    return None


def available() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None and bool(os.environ.get("WHISPER_MODEL"))


def _load():
    global _model
    with _lock:
        if _model is None:
            from faster_whisper import WhisperModel  # imported late: it is optional

            _model = WhisperModel(
                os.environ["WHISPER_MODEL"], device=os.environ.get("WHISPER_DEVICE", "cpu"), compute_type="int8", local_files_only=True
            )
        return _model


def run_model(path: Path) -> Transcript:
    """The one place that runs speech recognition (replaced in tests)."""
    try:
        model = _load()
        segments, info = model.transcribe(str(path), vad_filter=True, beam_size=5)
        parts = list(segments)
    except Exception:  # a missing model folder, a damaged file, an unsupported codec
        raise ComplaintError(422, "voice_unreadable", "The recording could not be read. Try another file or type the complaint.") from None
    text = " ".join(p.text.strip() for p in parts).strip()
    warnings: list[str] = []
    if parts and sum(p.avg_logprob for p in parts) / len(parts) < LOW_CLARITY:
        warnings.append("Parts of the recording were unclear, so some words may be wrong.")
    return Transcript(text=text, language=info.language, duration=float(info.duration), warnings=warnings)


def transcribe(data: bytes, *, consent: bool) -> Transcript:
    if not consent:
        raise ComplaintError(422, "consent_required", "Confirm that the caller agreed to be recorded before the recording is read.")
    if not data:
        raise ComplaintError(422, "empty_audio", "The recording is empty.")
    if len(data) > MAX_AUDIO_BYTES:
        raise ComplaintError(413, "audio_too_large", "The recording is larger than 25 MB.")
    kind = audio_kind(data)
    if kind is None:
        raise ComplaintError(415, "audio_type", "Only MP3, M4A, WAV, OGG and WebM recordings can be read.")
    if not available():
        raise ComplaintError(503, "voice_unavailable", "Voice transcription is not set up on this server yet. Type the complaint in instead.")
    with tempfile.TemporaryDirectory() as folder:  # removed, with the recording, when this block ends
        path = Path(folder) / f"recording.{kind}"
        path.write_bytes(data)
        result = run_model(path)
    if result.duration is not None and result.duration > MAX_SECONDS:
        raise ComplaintError(413, "audio_too_long", f"The recording is longer than {MAX_SECONDS // 60} minutes. Send a shorter one.")
    if len(result.text) < 3:
        raise ComplaintError(422, "no_speech", "No speech was found in the recording.")
    result.warnings.insert(0, "Speech recognition can mishear names, numbers and bus plates. Check the text against the recording.")
    if result.language not in KNOWN_LANGUAGES:
        result.warnings.append("The language was not recognised as Sinhala, Tamil or English; check the text carefully.")
    return result
