"""Pipeline: extract requirements -> assess against resume -> verify evidence -> score."""

from __future__ import annotations

from . import offline
from .evidence import verify
from .models import FitReport
from .scoring import fit_score, knockouts


def analyze(job_description: str, resume: str, mode: str = "llm", model: str | None = None,
            client=None) -> FitReport:
    if mode == "offline":
        title, reqs = offline.extract_requirements(job_description)
        assessments = offline.assess(reqs, resume)
        used_model = ""
    else:
        from .llm import DEFAULT_MODEL, ClaudeAnalyzer
        analyzer = ClaudeAnalyzer(model=model or DEFAULT_MODEL, client=client)
        title, reqs = analyzer.extract_requirements(job_description)
        assessments = analyzer.assess(reqs, resume)
        used_model = analyzer.model
    assessments = [verify(a, resume) for a in assessments]
    return FitReport(job_title=title, assessments=assessments, score=fit_score(assessments),
                     knockouts=knockouts(assessments), mode=mode, model=used_model)
