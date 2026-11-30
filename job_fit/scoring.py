"""Turn per-requirement assessments into an overall fit score."""

from __future__ import annotations

from .models import Assessment, Priority, Status

STATUS_POINTS = {Status.MET: 1.0, Status.PARTIAL: 0.5, Status.GAP: 0.0}
PRIORITY_WEIGHT = {Priority.MUST: 2.0, Priority.PREFERRED: 1.0}


def fit_score(assessments: list[Assessment]) -> float:
    """Weighted share of requirements met, 0-100. Must-haves count double."""
    total = sum(PRIORITY_WEIGHT[a.requirement.priority] for a in assessments)
    if total == 0:
        return 0.0
    got = sum(PRIORITY_WEIGHT[a.requirement.priority] * STATUS_POINTS[a.status] for a in assessments)
    return round(100 * got / total, 1)


def knockouts(assessments: list[Assessment]) -> list[str]:
    """Must-have requirements with no evidence at all: likely screening rejections."""
    return [a.requirement.text for a in assessments
            if a.requirement.priority == Priority.MUST and a.status == Status.GAP]


def verdict(score: float, n_knockouts: int) -> str:
    if n_knockouts >= 2:
        return "Weak fit: multiple must-have gaps are likely to fail screening."
    if score >= 75 and n_knockouts == 0:
        return "Strong fit: apply, and tailor the resume to the requirements below."
    if score >= 55:
        return "Moderate fit: apply if the gaps can be addressed honestly or are learnable."
    return "Weak fit: consider other roles or close the gaps first."
