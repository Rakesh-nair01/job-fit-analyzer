"""Render a FitReport as Markdown."""

from __future__ import annotations

from .models import FitReport, Status
from .scoring import verdict

ICON = {Status.MET: "Met", Status.PARTIAL: "Partial", Status.GAP: "Gap"}


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def to_markdown(report: FitReport) -> str:
    met = sum(a.status == Status.MET for a in report.assessments)
    partial = sum(a.status == Status.PARTIAL for a in report.assessments)
    gap = sum(a.status == Status.GAP for a in report.assessments)
    lines = [
        f"# Job fit report: {report.job_title}",
        "",
        f"**Fit score: {report.score:.0f}/100**  ",
        f"{verdict(report.score, len(report.knockouts))}",
        "",
        f"Requirements: {met} met, {partial} partial, {gap} gaps. "
        f"Mode: {report.mode}{f' ({report.model})' if report.model else ''}.",
        "",
    ]
    if report.knockouts:
        lines += ["## Must-have gaps (likely screening risks)", ""]
        lines += [f"- {k}" for k in report.knockouts] + [""]
    lines += ["## Requirement by requirement", "",
              "| # | Requirement | Priority | Status | Evidence from resume | Why |",
              "|---|---|---|---|---|---|"]
    for a in report.assessments:
        evidence = "<br>".join(f"\u201c{_cell(q)}\u201d" for q in a.evidence) or "—"
        flag = "" if a.verified else " (some cited evidence was not found and was removed)"
        lines.append(f"| {a.requirement.id} | {_cell(a.requirement.text)} | {a.requirement.priority.value} | "
                     f"{ICON[a.status]} | {evidence} | {_cell(a.rationale + flag)} |")
    todo = [a for a in report.assessments if a.status != Status.MET and a.suggestion]
    if todo:
        lines += ["", "## Honest next steps", ""]
        lines += [f"- **{a.requirement.id}** ({ICON[a.status]}): {a.suggestion}" for a in todo]
    lines += ["", "---", "_Evidence quotes are checked against the resume text; anything that cannot be "
              "found verbatim is discarded. This report judges what the resume says, not the candidate._", ""]
    return "\n".join(lines)
