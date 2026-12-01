"""Interview prep tests with fake Claude clients (no API key or network)."""

import inspect
import json
from types import SimpleNamespace

import pytest

from job_fit.prep import (InterviewPrepper, SalaryFigure, check_salaries, format_money,
                          normalise_questions, prep_to_markdown)

RESEARCH = {
    "company": "Northwind", "role": "Senior PM",
    "company_culture": "Remote-first and writing-heavy.",
    "current_trends": ["(Jan 2026) Launched an AI assistant"],
    "ratings": [{"site": "Glassdoor", "rating": "4.2/5", "reviews": "900", "url": "https://glassdoor.example/nw"}],
    "salary_data": [{"role": "Senior PM", "location": "India", "amount": "₹45-60 lakh", "source": "AmbitionBox",
                     "url": "https://ambitionbox.example/nw"}],
    "market_band": {"currency": "INR", "low": 4500000, "high": 6000000, "basis": "AmbitionBox"},
    "focus_areas": ["AI", "Payments"],
}


def questions(hard=8, medium=8, easy=4, prefix="Q"):
    out = []
    for level, n in (("hard", hard), ("medium", medium), ("easy", easy)):
        out += [{"difficulty": level, "question": f"{prefix} {level} {i}?", "why_asked": "w", "answer_tip": "t"}
                for i in range(n)]
    return out


def plan(realistic=5000000, ambitious=5800000, qs=None):
    return {"realistic_expected_salary": {"amount": realistic, "currency": "INR", "rationale": "mid band"},
            "ambitious_expected_salary": {"amount": ambitious, "currency": "INR", "rationale": "top band"},
            "prepare_about": {"from_job_description": ["Payments"], "industry": ["Fintech"],
                              "company_focus": ["AI assistant"]},
            "mock_interview": questions() if qs is None else qs}


def text_reply(obj, stop="end_turn", extra=()):
    return SimpleNamespace(stop_reason=stop,
                           content=list(extra) + [SimpleNamespace(type="text", text=json.dumps(obj), citations=None)])


def search_block(url, title):
    return SimpleNamespace(type="web_search_tool_result",
                           content=[SimpleNamespace(type="web_search_result", url=url, title=title)])


class FakeClient:
    def __init__(self, replies):
        self.replies, self.calls, self.messages = list(replies), [], self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_full_prep_with_web_search_sources():
    client = FakeClient([text_reply(RESEARCH, extra=[search_block("https://news.example/a", "News A")]),
                         text_reply(plan())])
    prep = InterviewPrepper(client=client).prepare("JD", "Resume", 4160000, "inr")
    assert prep.web_search_used and prep.currency == "INR"
    assert client.calls[0]["tools"][0]["name"] == "web_search"
    assert "tools" not in client.calls[1]
    assert [q.difficulty for q in prep.mock_interview].count("hard") == 8 and len(prep.mock_interview) == 20
    urls = [s["url"] for s in prep.sources]
    assert "https://news.example/a" in urls and "https://glassdoor.example/nw" in urls
    assert not prep.warnings
    md = prep_to_markdown(prep)
    for heading in ("Company Culture:", "Current Trends:", "Realistic Expected Salary",
                    "Ambitious Expected Salary", "Prepare About:", "Mock Interview"):
        assert heading in md


def test_pause_turn_is_continued():
    paused = SimpleNamespace(stop_reason="pause_turn", content=[search_block("https://x.example", "X")])
    client = FakeClient([paused, text_reply(RESEARCH), text_reply(plan())])
    prep = InterviewPrepper(client=client).prepare("JD", "Resume", 4160000)
    assert prep.company == "Northwind"
    assert client.calls[1]["messages"][-1]["role"] == "assistant"


def test_falls_back_when_web_search_unavailable():
    client = FakeClient([RuntimeError("tool not supported"), RuntimeError("tool not supported"),
                         text_reply(RESEARCH), text_reply(plan())])
    prep = InterviewPrepper(client=client).prepare("JD", "Resume", 4160000)
    assert not prep.web_search_used
    assert "tools" not in client.calls[2]
    assert "Web search was unavailable" in prep.warnings[0]


def test_missing_questions_are_requested_again():
    client = FakeClient([text_reply(RESEARCH), text_reply(plan(qs=questions(hard=6, easy=2))),
                         text_reply({"mock_interview": questions(8, 0, 4, prefix="New")})])
    prep = InterviewPrepper(client=client).prepare("JD", "Resume", 4160000)
    assert len(prep.mock_interview) == 20 and not prep.warnings


def test_quota_shortfall_is_reported():
    client = FakeClient([text_reply(RESEARCH), text_reply(plan(qs=questions(hard=5))),
                         text_reply({"mock_interview": []})])
    prep = InterviewPrepper(client=client).prepare("JD", "Resume", 4160000)
    assert len(prep.mock_interview) == 17
    assert any("short of: 3 hard" in w for w in prep.warnings)


def test_normalise_questions_caps_dedupes_and_drops_bad_items():
    raw = questions(hard=10) + [questions()[0], {"difficulty": "impossible", "question": "x"}, "junk",
                                {"difficulty": "easy", "question": ""}]
    qs, missing = normalise_questions(raw)
    assert len(qs) == 20 and not missing


def test_salaries_are_ordered_and_low_offers_flagged():
    low, high = SalaryFigure(3500000, "INR"), SalaryFigure(5000000, "INR")
    realistic, ambitious, warnings = check_salaries(high, low, 4160000, "INR")
    assert realistic.amount < ambitious.amount
    assert len(warnings) == 1 and "below your current CTC" in warnings[0]


def test_unparseable_salary_is_reported():
    client = FakeClient([text_reply(RESEARCH), text_reply(plan(realistic="unknown", ambitious="₹58,00,000"))])
    prep = InterviewPrepper(client=client).prepare("JD", "Resume", 4160000)
    assert prep.realistic is None and prep.ambitious.amount == 5800000
    assert any("could not be derived" in w for w in prep.warnings)


def test_format_money():
    assert format_money(4160000, "INR") == "₹41.6 lakh"
    assert format_money(12500000, "INR") == "₹1.25 crore"
    assert format_money(150000, "USD") == "$150,000"
    assert format_money(None, "EUR") == "—"


def test_web_search_tool_matches_installed_sdk():
    anthropic = pytest.importorskip("anthropic")
    from anthropic.resources.messages import Messages
    from pathlib import Path
    accepted = set(inspect.signature(Messages.create).parameters)
    client = FakeClient([text_reply(RESEARCH), text_reply(plan())])
    InterviewPrepper(client=client).prepare("JD", "Resume", 4160000)
    for call in client.calls:
        assert not set(call) - accepted
    tool = client.calls[0]["tools"][0]
    types_dir = Path(anthropic.__file__).parent / "types"
    literal = f'Literal["{tool["type"]}"]'
    assert any(literal in f.read_text() for f in types_dir.glob("web_search_tool_*_param.py")), \
        f"{tool['type']} is not a web search tool type in this SDK"


def test_messy_research_is_reformatted_without_searching_again():
    messy = SimpleNamespace(stop_reason="end_turn",
                            content=[SimpleNamespace(type="text", text="Here is what I found: culture is good.",
                                                     citations=None)])
    client = FakeClient([messy, text_reply(RESEARCH), text_reply(plan())])
    prep = InterviewPrepper(client=client).prepare("JD", "Resume", 4160000)
    assert prep.web_search_used and prep.company == "Northwind"
    assert "tools" not in client.calls[1] and len(client.calls) == 3
