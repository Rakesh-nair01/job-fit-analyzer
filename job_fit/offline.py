"""A transparent keyword baseline that runs without an API key.

It is deliberately simple and much less accurate than the Claude mode. It exists
so the tool can be demonstrated and tested offline, and as a baseline to compare
the LLM against.
"""

from __future__ import annotations

import re

from .models import Assessment, Priority, Requirement, Status

STOP = set("""a an and are as at be by can for from has have in into is it its of on or our
the their this to with you your we will who what able ability experience years strong
proven working work using use including such other related across within plus etc""".split())
PREFERRED_HINTS = ("preferred", "nice to have", "nice-to-have", "plus", "bonus", "ideally", "even better")
SECTION_PREFERRED = re.compile(r"(preferred|nice to have|nice-to-have|bonus|even better)", re.I)
SECTION_ANY = re.compile(r"^\s*#*\s*(requirements|qualifications|what you.ll bring|what we.re looking for|"
                         r"must[- ]haves?|preferred|nice to have|nice-to-have|bonus|even better|about you|"
                         r"who you are|you have|you will have|skills|what you.ll need|what you need)\b.*?:?\s*$", re.I)
REQUIREMENT_HINT = re.compile(r"\b(experience|years|knowledge|familiar|proficien|understanding|ability|"
                              r"skills?|degree|track record|comfortable|fluent|expertise)\w*", re.I)
BULLET = re.compile(r"^\s*(?:[-*\u2022o]|\d+[.)])\s+(.*)$")


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9+#/]+", text.lower()) if w not in STOP and len(w) > 1}


def extract_requirements(job_description: str) -> tuple[str, list[Requirement]]:
    lines = job_description.splitlines()
    title = next((l.strip() for l in lines if l.strip()), "Untitled role")
    reqs, in_section, preferred_section = [], False, False
    for line in lines:
        if SECTION_ANY.match(line):
            in_section = True
            preferred_section = bool(SECTION_PREFERRED.search(line))
            continue
        m = BULLET.match(line)
        if in_section and m:
            text = m.group(1).strip()
            preferred = preferred_section or _is_preferred(text)
            reqs.append(Requirement(id=f"R{len(reqs) + 1}", text=text,
                                    priority=Priority.PREFERRED if preferred else Priority.MUST))
    if not reqs:
        reqs = _fallback_requirements(job_description)
    return title, reqs


def _is_preferred(text: str) -> bool:
    """Only the main clause decides: in "4+ years in fintech; global launches are a plus", the
    "plus" applies to the second clause, so the requirement itself stays a must-have."""
    main = re.split(r";|\.\s|, (?:and |but )?(?:ideally|experience with)", text, maxsplit=1)[0].lower()
    return any(h in main for h in PREFERRED_HINTS)


def _fallback_requirements(job_description: str, limit: int = 15) -> list[Requirement]:
    """For postings without a recognised heading: use requirement-like bullets, then sentences."""
    candidates = [m.group(1).strip() for m in map(BULLET.match, job_description.splitlines()) if m]
    if not any(REQUIREMENT_HINT.search(c) for c in candidates):
        candidates = re.split(r"(?<=[.;!?])\s+|\n+", job_description)
    reqs = []
    for text in candidates:
        text = text.strip(" -*\u2022\t")
        if 4 <= len(text.split()) <= 60 and REQUIREMENT_HINT.search(text):
            preferred = _is_preferred(text)
            reqs.append(Requirement(id=f"R{len(reqs) + 1}", text=text,
                                    priority=Priority.PREFERRED if preferred else Priority.MUST))
            if len(reqs) == limit:
                break
    return reqs


def _sentences(resume: str) -> list[str]:
    parts = re.split(r"(?<=[.;])\s+|\n+", resume)
    return [p.strip(" -*\u2022\t") for p in parts if len(p.split()) >= 4]


def assess(requirements: list[Requirement], resume: str) -> list[Assessment]:
    sentences = _sentences(resume)
    out = []
    for r in requirements:
        need = _words(r.text)
        best, overlap = "", 0.0
        for s in sentences:
            score = len(need & _words(s)) / max(1, len(need))
            if score > overlap:
                best, overlap = s, score
        if overlap >= 0.5:
            status = Status.MET
        elif overlap >= 0.25:
            status = Status.PARTIAL
        else:
            status = Status.GAP
        evidence = [best] if status != Status.GAP else []
        out.append(Assessment(
            requirement=r, status=status, evidence=evidence,
            rationale=f"Keyword overlap {overlap:.0%} with the closest resume line.",
            suggestion="" if status == Status.MET else
            "Check whether existing experience covers this and, if so, describe it in the posting's words."))
    return out
