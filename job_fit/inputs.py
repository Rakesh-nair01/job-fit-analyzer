"""Read job descriptions and resumes from uploaded files (.pdf, .docx, .doc, .txt, .md)."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import unicodedata

ALLOWED_TYPES = ["pdf", "docx", "doc", "txt", "md"]


def _clean(text: str) -> str:
    # NFKC turns PDF ligatures like "ﬀ" back into "ff", so evidence quotes match.
    return unicodedata.normalize("NFKC", text).replace("\x00", "").strip()


def _read_pdf(data: bytes) -> str:
    from pypdf import PdfReader  # imported lazily
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _read_docx(data: bytes) -> str:
    from docx import Document  # python-docx
    doc = Document(io.BytesIO(data))
    lines = [p.text for p in doc.paragraphs]
    for table in doc.tables:  # many resumes put whole sections in tables
        for row in table.rows:
            cells = []
            for cell in row.cells:
                if cell.text.strip() and cell.text not in cells:
                    cells.append(cell.text.strip())
            if cells:
                lines.append(" | ".join(cells))
    return "\n".join(lines)


def _read_doc(data: bytes) -> str:
    """Legacy Word 97-2003 files, via antiword (installed from packages.txt on the server)."""
    exe = shutil.which("antiword")
    if not exe:
        raise ValueError("Old .doc files can't be read on this server. Save it as .docx or PDF and upload again.")
    with tempfile.NamedTemporaryFile(suffix=".doc", delete=False) as tmp:
        tmp.write(data)
        path = tmp.name
    try:
        out = subprocess.run([exe, "-w", "0", path], capture_output=True, timeout=20,
                             env={**os.environ, "LANG": "C.UTF-8"})
    finally:
        os.unlink(path)
    if out.returncode != 0:
        raise ValueError("This .doc file couldn't be read. Save it as .docx or PDF and upload again.")
    return out.stdout.decode("utf-8", errors="replace")


def read_upload(name: str, data: bytes) -> str:
    """Return plain text from an uploaded file."""
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if ext == "pdf":
        text = _read_pdf(data)
    elif ext == "docx":
        text = _read_docx(data)
    elif ext == "doc":
        text = _read_doc(data)
    elif ext in ("txt", "md"):
        text = data.decode("utf-8", errors="replace")
    else:
        raise ValueError("Please upload a .pdf, .docx, .doc, .txt or .md file.")
    text = _clean(text)
    if not text:
        raise ValueError("No text could be found in this file. If it's a scanned image, upload a text-based "
                         "PDF or a Word file instead.")
    return text
