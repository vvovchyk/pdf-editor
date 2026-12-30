import io
import json

import pymupdf
import pytest
from PIL import Image

from app import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setitem(app.config, "TESTING", True)
    return app.test_client()


def original_pdf(rotation=0):
    with pymupdf.open() as document:
        page = document.new_page(width=200, height=300)
        page.insert_text((40, 60), "SECRET")
        page.set_rotation(rotation)
        document.set_metadata({"title": "SECRET metadata"})
        document.embfile_add("secret.txt", b"SECRET attachment")
        return document.tobytes()


def post_export(client, data, regions):
    return client.post("/redact/export", data={
        "pdf": (io.BytesIO(data), "test.pdf"),
        "regions": json.dumps(regions),
    })


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_redaction_burns_pixels_and_discards_original_pdf_content(client, rotation):
    original = original_pdf(rotation)
    with pymupdf.open(stream=original, filetype="pdf") as source:
        page = source[0]
        text_rect = page.search_for("SECRET")[0] * page.rotation_matrix
        bounds = pymupdf.Rect(text_rect.x0 / page.rect.width, text_rect.y0 / page.rect.height,
                              text_rect.x1 / page.rect.width, text_rect.y1 / page.rect.height)
        region = {"page": 1, "x0": bounds.x0, "y0": bounds.y0, "x1": bounds.x1, "y1": bounds.y1}
    response = post_export(client, original, [region])
    assert response.status_code == 200
    with pymupdf.open(stream=response.data, filetype="pdf") as result:
        assert result.page_count == 1
        assert not result[0].get_text().strip()
        assert not result.metadata.get("title")
        assert result.embfile_count() == 0
        pixmap = result[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csRGB)
        x = int((bounds.x0 + bounds.x1) / 2 * pixmap.width)
        y = int((bounds.y0 + bounds.y1) / 2 * pixmap.height)
        assert pixmap.pixel(x, y) == (0, 0, 0)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
        marked = image.crop((int(bounds.x0 * image.width) + 1, int(bounds.y0 * image.height) + 1,
                             int(bounds.x1 * image.width) - 1, int(bounds.y1 * image.height) - 1))
        assert marked.getextrema() == ((0, 0), (0, 0), (0, 0))
    assert b"SECRET" not in response.data


@pytest.mark.parametrize("regions", [[], [{"page": 1, "x0": 0, "y0": 0, "x1": 0, "y1": 1}],
                                    [{"page": 2, "x0": 0, "y0": 0, "x1": 1, "y1": 1}],
                                    [{"page": 1, "x0": -0.1, "y0": 0, "x1": 1, "y1": 1}],
                                    [{"page": 1, "x0": float("nan"), "y0": 0, "x1": 1, "y1": 1}]])
def test_redaction_rejects_invalid_selections(client, regions):
    assert post_export(client, original_pdf(), regions).status_code == 400


def test_preview_shows_page_count_and_rejects_invalid_pages(client):
    response = client.post("/redact/preview", data={
        "pdf": (io.BytesIO(original_pdf()), "test.pdf"), "page": "1"
    })
    assert response.status_code == 200
    assert response.json["pageCount"] == 1
    response = client.post("/redact/preview", data={
        "pdf": (io.BytesIO(original_pdf()), "test.pdf"), "page": "2"
    })
    assert response.status_code == 400
