"""Resume tailoring tests with a fake Claude client."""

import json
from pathlib import Path
from types import SimpleNamespace

from job_fit.analyzer import analyze
from job_fit.models import Status
from job_fit.tailor import ResumeTailor, new_numbers

EXAMPLES = Path(__file__).parent.parent / "examples"
RESUME = (EXAMPLES / "sample_resume.txt").read_text()
JD = (EXAMPLES / "sample_job_description.txt").read_text()


class FakeClient:
    def __init__(self, replies):
        self.replies, self.calls, self.messages = list(replies), [], self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(self.replies.pop(0)))])


def test_new_numbers_flags_only_invented_figures():
    assert new_numbers("Grew revenue 45% for 62 clients; $700K deal", "Grew revenue 45% for 62 clients; $700K; cut churn 30%") == ["30%"]
    assert new_numbers("2,000 users", "2000 users") == []


def test_tailor_checks_numbers_quotes_and_rescores_same_requirements():
    report = analyze(JD, RESUME, mode="offline")
    reqs = report.assessments
    tailored_text = RESUME + "\nCut churn 30% across the merchant base."
    client = FakeClient([
        {"tailored_resume": tailored_text,
         "changes": [{"section": "Summary", "before": "this sentence is not in the resume at all", "after": "x",
                      "reason": "Helps R2", "requirement_ids": ["R2"]},
                     {"section": "Experience", "before": "Improved product adoption 35%", "after": "y",
                      "reason": "Helps R2", "requirement_ids": ["R2"]}],
         "add_if_true": [{"requirement_id": "R4", "question": "Have you run A/B tests?"}]},
        {"assessments": [{"id": a.requirement.id, "status": "met",
                          "evidence": ["Improved product adoption 35% by redesigning onboarding"],
                          "rationale": "ok"} for a in reqs]},
    ])
    t = ResumeTailor(client=client).tailor(JD, RESUME, report)
    assert t.new_numbers == ["30%"] and "30%" in t.warnings[0]
    assert t.changes[0].before == "" and t.changes[1].before == "Improved product adoption 35%"
    assert [a.requirement.id for a in t.report.assessments] == [a.requirement.id for a in reqs]
    assert all(a.status == Status.MET for a in t.report.assessments) and t.report.score == 100
    assert t.add_if_true[0]["question"].startswith("Have you")


def test_rescoring_still_verifies_quotes():
    report = analyze(JD, RESUME, mode="offline")
    client = FakeClient([
        {"tailored_resume": RESUME, "changes": [], "add_if_true": []},
        {"assessments": [{"id": a.requirement.id, "status": "met", "evidence": ["Ran 50 A/B tests on checkout"],
                          "rationale": "invented"} for a in report.assessments]},
    ])
    t = ResumeTailor(client=client).tailor(JD, RESUME, report)
    assert t.report.score == 0 and not t.warnings
