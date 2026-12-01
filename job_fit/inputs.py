"""Read job descriptions and resumes from uploaded files."""

from __future__ import annotations

import io
import unicodedata


def read_upload(name: str, data: bytes) -> str:
    """Return plain text from a .txt, .md or .pdf upload."""
    lower = name.lower()
    if lower.endswith(".pdf"):
        from pypdf import PdfReader  # imported lazily: only the web app needs it
        reader = PdfReader(io.BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        return unicodedata.normalize("NFKC", text).strip()  # turn ligatures like "ﬀ" back into "ff"
    if lower.endswith((".txt", ".md")):
        return data.decode("utf-8", errors="replace").strip()
    raise ValueError("Please upload a .txt, .md or .pdf file.")
