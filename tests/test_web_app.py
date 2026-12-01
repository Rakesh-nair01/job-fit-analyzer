"""Headless tests of the Streamlit demo (offline mode, no API key or network)."""

import os
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).parent.parent / "streamlit_app.py")
EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_showcase_renders_baseline_without_key():
    at = st_testing.AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("Fit score" == m.label for m in at.metric)
    assert any("offline keyword baseline" in i.value for i in at.info)


def test_try_it_offline_analysis():
    at = st_testing.AppTest.from_file(APP, default_timeout=30).run()
    at.text_area(key="txt-jd").set_value((EXAMPLES / "sample_job_description.txt").read_text())
    at.text_area(key="txt-cv").set_value((EXAMPLES / "sample_resume.txt").read_text())
    at.button[0].click().run()
    assert not at.exception
    assert any("keyword baseline" in i.value for i in at.info)
    assert len(at.dataframe) >= 2  # showcase table + this result


def test_try_it_requires_both_inputs():
    at = st_testing.AppTest.from_file(APP, default_timeout=30).run()
    at.button[0].click().run()
    assert any("both a job description and a resume" in e.value for e in at.error)


def test_try_it_result_survives_a_rerun():
    at = st_testing.AppTest.from_file(APP, default_timeout=30).run()
    at.text_area(key="txt-jd").set_value((EXAMPLES / "sample_job_description.txt").read_text())
    at.text_area(key="txt-cv").set_value((EXAMPLES / "sample_resume.txt").read_text())
    at.button[0].click().run()
    tables = len(at.dataframe)
    at.run()  # any rerun, e.g. clicking a download button
    assert len(at.dataframe) == tables >= 2


def test_interview_prep_requires_a_key():
    at = st_testing.AppTest.from_file(APP, default_timeout=30).run()
    at.text_area(key="txt-jd").set_value("Senior PM\nRequirements:\n- 5 years of product experience")
    at.text_area(key="txt-cv").set_value("Product manager for 6 years at Brightline Software.")
    at.number_input(key="prep-ctc").set_value(4160000)
    next(b for b in at.button if b.label == "Generate interview prep").click().run()
    assert not at.exception
    assert any("needs your Anthropic API key" in e.value for e in at.error)


def test_interview_prep_renders_all_sections():
    from job_fit.prep import InterviewPrep, Question, SalaryFigure
    prep = InterviewPrep(
        company="Northwind", role="Senior PM", company_culture="Remote-first.", current_trends=["(2026) Growth"],
        ratings=[{"site": "Glassdoor", "rating": "4.2/5", "reviews": "900"}],
        salary_data=[{"role": "Senior PM", "location": "India", "amount": "₹50 lakh", "source": "AmbitionBox"}],
        market_band={"basis": "AmbitionBox"}, focus_areas=["AI"], current_ctc=4160000, currency="INR",
        realistic=SalaryFigure(5000000, "INR", "mid"), ambitious=SalaryFigure(5800000, "INR", "top"),
        prepare_about={"from_job_description": ["Payments"], "industry": ["Fintech"], "company_focus": ["AI"]},
        mock_interview=[Question(l, f"{l} {i}?", "w", "t") for l, n in (("hard", 8), ("medium", 8), ("easy", 4))
                        for i in range(n)],
        sources=[{"title": "A", "url": "https://a.example"}])
    at = st_testing.AppTest.from_file(APP, default_timeout=30)
    at.session_state["prep"] = prep
    at.run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    for heading in ("Company Culture:", "Current Trends:", "Prepare About:", "Mock Interview"):
        assert heading in text
    labels = [m.label for m in at.metric]
    assert "Realistic Expected Salary" in labels and "Ambitious Expected Salary" in labels
    assert sum(e.label.startswith(("🔴", "🟠", "🟢")) for e in at.expander) == 20
