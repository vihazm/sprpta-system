"""Photo reading with the real OCR. Skipped where the language files are not installed (see README.md)."""

import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.core.config import settings
from app.services import intake_sources

TESSDATA = Path(settings.tessdata_prefix or Path(__file__).resolve().parents[1] / "tessdata")
LINE = "The bus SP NB-2345 was late."

pytestmark = pytest.mark.skipif(not (TESSDATA / "eng.traineddata").is_file(), reason="OCR language files not installed")


@pytest.fixture(autouse=True)
def tessdata(monkeypatch):
    monkeypatch.setattr(settings, "tessdata_prefix", str(TESSDATA))


def written(mode="RGB", background="white") -> Image.Image:
    image = Image.new(mode, (700, 140), background)
    ImageDraw.Draw(image).text((30, 45), LINE, fill="black", font=ImageFont.load_default(size=36))
    return image


def saved(image: Image.Image, kind="PNG", **options) -> bytes:
    out = io.BytesIO()
    image.save(out, kind, **options)
    return out.getvalue()


def test_reads_a_jpg_and_a_png():
    for content in (saved(written()), saved(written(), "JPEG")):
        assert "SP NB-2345" in intake_sources.read_photo(content)


def test_reads_a_transparent_screenshot():
    content = saved(written("RGBA", (0, 0, 0, 0)))
    assert "SP NB-2345" in intake_sources.read_photo(content)


def test_reads_a_photo_the_camera_saved_sideways():
    tag = Image.Exif()
    tag[0x0112] = 6  # "turn a quarter clockwise to view"
    content = saved(written().transpose(Image.Transpose.ROTATE_90), "JPEG", exif=tag)
    assert "SP NB-2345" in intake_sources.read_photo(content)


def test_reads_a_cmyk_jpg():
    assert "SP NB-2345" in intake_sources.read_photo(saved(written().convert("CMYK"), "JPEG"))
