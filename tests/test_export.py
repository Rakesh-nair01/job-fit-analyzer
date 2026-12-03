"""Word and PDF export of the tailored resume."""

import io

import pytest

from job_fit.export import file_stem, parse_resume, plain, runs, to_docx, to_pdf

RESUME = """# Alex Morgan
Senior Product Manager · Payments
alex@example.com | linkedin.com/in/alex

## Summary
Grew revenue **45%** across 62 merchants; *remote-first*. Pay band \\$170K–\\$240K, ₹41.6 lakh.

## Experience
### Product Manager, Brightline | 2021 - Present
- Built checkout on Stripe APIs → +20% conversion
- Cut errors −60%
---
"""


def test_parse_blocks():
    kinds = [b.kind for b in parse_resume(RESUME)]
    assert kinds == ["name", "contact", "contact", "heading", "para", "heading", "subheading", "bullet", "bullet"]
    assert "$170K" in parse_resume(RESUME)[4].text  # Streamlit's \\$ escape is undone


def test_inline_runs():
    assert runs("a **b** *c*") == [("a ", False, False), ("b", True, False), (" ", False, False), ("c", False, True)]
    assert plain("**Alex** Morgan") == "Alex Morgan"


def test_file_stem():
    assert file_stem(RESUME) == "Alex_Morgan_Tailored_Resume"
    assert file_stem("no name here") == "Resume_Tailored_Resume"


def test_docx_export_keeps_text_and_formatting():
    from docx import Document
    doc = Document(io.BytesIO(to_docx(RESUME)))
    paras = doc.paragraphs
    assert paras[0].text == "Alex Morgan" and paras[0].runs[0].bold
    assert any(p.text == "SUMMARY" for p in paras)
    assert any(p.style.name == "List Bullet" and "Stripe APIs → +20%" in p.text for p in paras)
    assert any("$170K–$240K, ₹41.6 lakh" in p.text for p in paras)
    bold = [r.text for p in paras for r in p.runs if r.bold]
    assert "45%" in bold


def test_pdf_export_is_text_based_and_unicode_safe():
    pypdf = pytest.importorskip("pypdf")
    data = to_pdf(RESUME)
    assert data.startswith(b"%PDF")
    text = pypdf.PdfReader(io.BytesIO(data)).pages[0].extract_text()
    for expected in ("Alex Morgan", "SUMMARY", "Stripe APIs", "₹41.6 lakh", "$170K"):
        assert expected in text
