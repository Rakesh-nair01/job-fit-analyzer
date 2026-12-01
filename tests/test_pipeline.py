"""End-to-end tests with a fake Claude client, so no API key or network is needed."""

import json
from pathlib import Path
from types import SimpleNamespace

from job_fit.analyzer import analyze
from job_fit.models import Status
from job_fit.report import to_markdown

EXAMPLES = Path(__file__).parent.parent / "examples"


class FakeClient:
    """Returns canned JSON replies, including one invented quote the guardrail must catch."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.messages = self

    def create(self, **kwargs):
        text = json.dumps(self.replies.pop(0))
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])


def test_llm_pipeline_verifies_evidence():
    resume = (EXAMPLES / "sample_resume.txt").read_text()
    jd = (EXAMPLES / "sample_job_description.txt").read_text()
    client = FakeClient([
        {"job_title": "Senior Product Manager", "requirements": [
            {"id": "R1", "text": "5+ years of product management", "priority": "must", "category": "experience"},
            {"id": "R2", "text": "Experience running A/B tests", "priority": "must", "category": "skill"},
        ]},
        {"assessments": [
            {"id": "R1", "status": "met", "evidence": ["Product Manager, Brightline Software"],
             "rationale": "Six years as PM.", "suggestion": ""},
            {"id": "R2", "status": "met", "evidence": ["Ran 30+ A/B tests on checkout"],  # invented
             "rationale": "Claims experiments.", "suggestion": "Add experiment examples."},
        ]},
    ])
    report = analyze(jd, resume, mode="llm", client=client)
    r1, r2 = report.assessments
    assert r1.status == Status.MET
    assert r2.status == Status.GAP and not r2.verified   # invented quote removed
    assert report.knockouts == ["Experience running A/B tests"]
    assert "could not be found" in to_markdown(report)


def test_offline_mode_runs_on_examples():
    report = analyze((EXAMPLES / "sample_job_description.txt").read_text(),
                     (EXAMPLES / "sample_resume.txt").read_text(), mode="offline")
    assert report.assessments and 0 <= report.score <= 100
    assert all(a.verified for a in report.assessments)


def test_offline_finds_requirements_without_headings():
    jd = ("Senior Product Manager\nWe are hiring a PM with 5+ years of B2B SaaS experience. "
          "You enjoy talking to customers. Familiarity with SQL is a plus.")
    report = analyze(jd, (EXAMPLES / "sample_resume.txt").read_text(), mode="offline")
    texts = [a.requirement.text for a in report.assessments]
    assert len(texts) == 2 and report.assessments[1].requirement.priority.value == "preferred"


def test_plus_in_a_later_clause_keeps_requirement_must():
    from job_fit.offline import extract_requirements
    _, reqs = extract_requirements("PM\nWhat we're looking for\n"
                                   "- 4+ years in payments or fintech; experience with global launches is a plus.\n"
                                   "- Familiarity with WordPress is a plus.")
    assert [r.priority.value for r in reqs] == ["must", "preferred"]
