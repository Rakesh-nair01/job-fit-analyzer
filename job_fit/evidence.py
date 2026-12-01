"""Guardrail: every piece of evidence must actually appear in the resume.

LLMs can paraphrase, embellish or invent. The analyzer asks the model for
verbatim quotes and then checks each quote against the resume text. Anything
that cannot be found is dropped, and the requirement is downgraded, so the
report never credits a candidate with experience they did not write down.
"""

from __future__ import annotations

import re
import unicodedata

from .models import Assessment, Status


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()   # PDF ligatures such as "ﬀ" become "ff"
    text = re.sub(r"[‘’“”]", "'", text)   # curly quotes
    text = re.sub(r"[–—]", "-", text)                 # dashes
    text = re.sub(r"[^a-z0-9%$+.'\- ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def quote_in_resume(quote: str, resume: str, min_words: int = 3) -> bool:
    """True if `quote` (or a long-enough contiguous part of it) appears in `resume`."""
    q, r = _normalise(quote), _normalise(resume)
    if not q:
        return False
    if q in r:
        return True
    # Allow the model to trim a quote: accept if a contiguous run of words covering
    # at least 80% of the quote (and at least `min_words` words) is present.
    words = q.split()
    need = max(min_words, int(len(words) * 0.8 + 0.999))
    for size in range(len(words), need - 1, -1):
        for start in range(0, len(words) - size + 1):
            if " ".join(words[start:start + size]) in r:
                return True
    return False


def verify(assessment: Assessment, resume: str) -> Assessment:
    """Drop unverifiable quotes and downgrade the status if evidence disappears."""
    kept = [q for q in assessment.evidence if quote_in_resume(q, resume)]
    if len(kept) < len(assessment.evidence):
        assessment.verified = False
    assessment.evidence = kept
    if not kept and assessment.status in (Status.MET, Status.PARTIAL):
        assessment.status = Status.GAP
        assessment.rationale = (assessment.rationale + " (Downgraded: the cited evidence "
                                "could not be found in the resume.)").strip()
    elif len(kept) == 1 and assessment.status == Status.MET and not assessment.verified:
        assessment.status = Status.PARTIAL
    return assessment
