"""Tailor a resume to a job description without inventing anything, then re-score it.

Guardrails in code:
- Every number in the tailored resume (percentages, money, counts, years) must already appear in the
  original resume; any that don't are flagged for the user to remove or confirm.
- "Before" quotes in the change list must exist in the original resume, or they are blanked.
- The tailored resume is re-assessed against the SAME requirements as the original report, so the
  before/after scores are directly comparable.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .evidence import quote_in_resume, verify
from .llm import DEFAULT_MODEL, ClaudeAnalyzer, _parse_json, _prompt
from .models import FitReport
from .scoring import fit_score, knockouts

NUMBER = re.compile(r"(?<![\w.])(?:[$€£₹]\s?)?\d[\d,]*(?:\.\d+)?\s?(?:%|[kKmMbB]\b|\+)?")


@dataclass
class Change:
    section: str
    before: str
    after: str
    reason: str
    requirement_ids: list[str] = field(default_factory=list)


@dataclass
class TailoredResume:
    text: str
    changes: list[Change]
    add_if_true: list[dict]
    new_numbers: list[str]
    report: FitReport | None = None  # the tailored resume scored against the original requirements
    warnings: list[str] = field(default_factory=list)


def _number_key(token: str) -> str:
    return re.sub(r"[\s,$€£₹+]", "", token).lower().rstrip("%kmb")


def new_numbers(original: str, tailored: str) -> list[str]:
    """Numbers in the tailored text that don't appear anywhere in the original."""
    known = {_number_key(t) for t in NUMBER.findall(original)}
    seen, out = set(), []
    for token in NUMBER.findall(tailored):
        key = _number_key(token)
        if key and key not in known and key not in seen:
            seen.add(key)
            out.append(token.strip())
    return out


class ResumeTailor:
    def __init__(self, model: str = DEFAULT_MODEL, client=None):
        self.analyzer = ClaudeAnalyzer(model=model, client=client)

    def tailor(self, job_description: str, resume: str, report: FitReport) -> TailoredResume:
        assessment = "\n".join(
            f"{a.requirement.id} [{a.requirement.priority.value}] {a.status.value.upper()}: {a.requirement.text}"
            for a in report.assessments)
        reply = self.analyzer.client.messages.create(
            model=self.analyzer.model, max_tokens=16000, system=_prompt("tailor_resume.txt"),
            messages=[{"role": "user", "content":
                       f"<fit_assessment>\n{assessment}\n</fit_assessment>\n"
                       f"<job_description>\n{job_description}\n</job_description>\n"
                       f"<original_resume>\n{resume}\n</original_resume>"}])
        data = _parse_json("".join(b.text for b in reply.content if getattr(b, "type", "") == "text"))
        text = str(data.get("tailored_resume", "")).strip()
        if not text:
            raise ValueError("The tailored resume came back empty.")

        changes = []
        for c in data.get("changes", []):
            if not isinstance(c, dict):
                continue
            before = str(c.get("before", "")).strip()
            if before and not quote_in_resume(before, resume):
                before = ""  # don't show a "before" the original doesn't contain
            changes.append(Change(str(c.get("section", "")).strip(), before, str(c.get("after", "")).strip(),
                                  str(c.get("reason", "")).strip(),
                                  [str(i) for i in c.get("requirement_ids", []) if i]))
        tailored = TailoredResume(text=text, changes=changes,
                                  add_if_true=[a for a in data.get("add_if_true", []) if isinstance(a, dict)],
                                  new_numbers=new_numbers(resume, text))
        if tailored.new_numbers:
            tailored.warnings.append(
                "These figures aren't in your original resume: " + ", ".join(tailored.new_numbers) +
                ". Remove them unless they are true and you can back them up.")

        # Re-score against the same requirements so the comparison is like for like.
        reqs = [a.requirement for a in report.assessments]
        assessments = [verify(a, text) for a in self.analyzer.assess(reqs, text)]
        tailored.report = FitReport(job_title=report.job_title, assessments=assessments,
                                    score=fit_score(assessments), knockouts=knockouts(assessments),
                                    mode="llm", model=self.analyzer.model)
        return tailored
