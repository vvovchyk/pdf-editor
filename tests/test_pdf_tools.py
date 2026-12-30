import io
import zipfile

import pymupdf
import pytest

import app as app_module
from app import app
from services.page_store import PageStore


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "TESTING", True)
    monkeypatch.setitem(app.config, "SESSION_COOKIE_SECURE", False)
    monkeypatch.setattr(app_module, "PAGE_STORE", PageStore(tmp_path / "state.sqlite3"))
    return app.test_client()


def pdf(*labels):
    with pymupdf.open() as document:
        for label in labels:
            page = document.new_page()
            page.insert_text((72, 72), label)
        return document.tobytes()


def page_texts(data):
    with pymupdf.open(stream=data, filetype="pdf") as document:
        return [page.get_text().strip() for page in document]


def test_merge_keeps_file_and_page_order(client):
    response = client.post("/merge/", data={
        "pdfs": [(io.BytesIO(pdf("one", "two")), "a.pdf"),
                 (io.BytesIO(pdf("three")), "b.pdf")]
    })
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert page_texts(response.data) == ["one", "two", "three"]


@pytest.mark.parametrize("ranges", ["0", "1-4", "3-1", "1, 1", "1,x", "", "9" * 1001])
def test_split_rejects_bad_ranges(client, ranges):
    response = client.post("/split/", data={
        "pdf": (io.BytesIO(pdf("one", "two", "three")), "test.pdf"),
        "ranges": ranges,
        "output": "combined",
    })
    assert response.status_code == 400


@pytest.mark.parametrize("mode", ["combined", "separate"])
def test_split_extracts_ranges_in_order(client, mode):
    response = client.post("/split/", data={
        "pdf": (io.BytesIO(pdf("one", "two", "three")), "test.pdf"),
        "ranges": "3, 1-2",
        "output": mode,
    })
    assert response.status_code == 200
    if mode == "combined":
        assert page_texts(response.data) == ["three", "one", "two"]
    else:
        with zipfile.ZipFile(io.BytesIO(response.data)) as archive:
            assert archive.namelist() == ["part-1.pdf", "part-2.pdf"]
            assert page_texts(archive.read("part-1.pdf")) == ["three"]
            assert page_texts(archive.read("part-2.pdf")) == ["one", "two"]


def test_merge_rejects_invalid_pdf(client):
    response = client.post("/merge/", data={
        "pdfs": [(io.BytesIO(pdf("one")), "good.pdf"),
                 (io.BytesIO(b"not a pdf"), "bad.pdf")]
    })
    assert response.status_code == 400
    assert b"not a valid PDF" in response.data


def test_merge_enforces_total_page_limit(client):
    response = client.post("/merge/", data={
        "pdfs": [(io.BytesIO(pdf(*(["page"] * 100))), "a.pdf"),
                 (io.BytesIO(pdf("extra")), "b.pdf")]
    })
    assert response.status_code == 400
    assert b"at most 100 pages" in response.data


def test_tools_respect_proxy_prefix(client):
    response = client.get("/merge/", headers={"X-Forwarded-Prefix": "/pdf-cleaner"})
    assert response.status_code == 200
    assert b"/pdf-cleaner/static/pdf_merge/merge.js" in response.data
    assert b"https://sackofhacks.com/pdf-cleaner/merge/" in response.data


def test_merge_does_not_replace_cleaner_document(client):
    original = pdf("cleaner original")
    assert client.post("/load_pdf", data={"pdf": (io.BytesIO(original), "original.pdf")}).status_code == 200
    response = client.post("/merge/", data={
        "pdfs": [(io.BytesIO(pdf("one")), "a.pdf"),
                 (io.BytesIO(pdf("two")), "b.pdf")]
    })
    assert response.status_code == 200
    saved = client.post("/save_pdf", json={"quality": 80, "changedPages": []})
    assert saved.status_code == 200
    assert page_texts(saved.data) == ["cleaner original"]


def test_upload_too_large_shows_tool_error(client, monkeypatch):
    monkeypatch.setitem(app.config, "MAX_CONTENT_LENGTH", 500)
    response = client.post("/split/", data={
        "pdf": (io.BytesIO(pdf("page")), "test.pdf"),
        "ranges": "1",
        "output": "combined",
    })
    assert response.status_code == 413
    assert b"The request exceeds the maximum allowed size." in response.data
