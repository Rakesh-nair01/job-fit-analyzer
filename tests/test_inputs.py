import io
import shutil

import pytest

from job_fit.inputs import ALLOWED_TYPES, read_upload


def test_allowed_types():
    assert set(ALLOWED_TYPES) == {"pdf", "docx", "doc", "txt", "md"}


def test_reads_text_and_markdown():
    assert read_upload("cv.txt", "Product Manager\nSQL".encode()) == "Product Manager\nSQL"
    assert read_upload("cv.md", b"# Alex\n- SQL") == "# Alex\n- SQL"


def test_rejects_unknown_types():
    with pytest.raises(ValueError, match="Please upload"):
        read_upload("cv.rtf", b"...")


def test_rejects_empty_files():
    with pytest.raises(ValueError, match="No text"):
        read_upload("cv.txt", b"  \n ")


def test_reads_docx_paragraphs_and_tables():
    docx = pytest.importorskip("docx")
    doc = docx.Document()
    doc.add_paragraph("Alex Morgan")
    doc.add_paragraph("Improved trade-oﬀs and adoption 35%")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Skills", "SQL, Mixpanel"
    buf = io.BytesIO()
    doc.save(buf)
    text = read_upload("cv.docx", buf.getvalue())
    assert "Alex Morgan" in text and "trade-offs" in text and "Skills | SQL, Mixpanel" in text


def test_corrupt_docx_raises():
    with pytest.raises(Exception):
        read_upload("cv.docx", b"not a zip")


def test_doc_without_antiword(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(ValueError, match="Save it as .docx"):
        read_upload("cv.doc", b"\xd0\xcf\x11\xe0")


def test_doc_with_antiword(monkeypatch):
    import subprocess
    from types import SimpleNamespace
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/antiword")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0, stdout=b"Alex Morgan\nSQL"))
    assert read_upload("cv.doc", b"\xd0\xcf\x11\xe0") == "Alex Morgan\nSQL"
