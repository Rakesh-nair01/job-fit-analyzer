"""Headless tests of the web app (no API key or network)."""

from pathlib import Path
from types import SimpleNamespace

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).parent.parent / "streamlit_app.py")
EXAMPLES = Path(__file__).parent.parent / "examples"
JD = (EXAMPLES / "sample_job_description.txt").read_bytes()
CV = (EXAMPLES / "sample_resume.txt").read_bytes()


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def app():
    return st_testing.AppTest.from_file(APP, default_timeout=30).run()


def button(at, key):
    return next(b for b in at.button if b.key == key)


def upload_both(at):
    at.file_uploader(key="up-jd").set_value(("job.txt", JD, "text/plain"))
    at.file_uploader(key="up-cv").set_value(("resume.txt", CV, "text/plain"))
    return at.run()


def all_markdown(at):
    return " ".join(m.value for m in at.markdown)


def test_page_loads_without_key_and_has_no_downloads_before_tailoring():
    at = app()
    assert not at.exception
    assert "Know your fit before you apply" in all_markdown(at)
    assert not at.get("download_button")


def test_no_paste_boxes_and_analyze_waits_for_both_inputs():
    at = app()
    assert not at.text_area  # uploads and links only
    assert button(at, "analyze-btn").disabled
    at.file_uploader(key="up-jd").set_value(("job.txt", JD, "text/plain"))
    at.run()
    assert button(at, "analyze-btn").disabled
    at.file_uploader(key="up-cv").set_value(("resume.txt", CV, "text/plain"))
    at.run()
    assert not button(at, "analyze-btn").disabled


def test_offline_fit_check_and_result_survives_reruns():
    at = upload_both(app())
    button(at, "analyze-btn").click().run()
    assert not at.exception
    assert [b for b in at.button if b.key == "tailor-btn"]
    at.run()  # any later interaction reruns the script
    assert [b for b in at.button if b.key == "tailor-btn"]
    assert 'class="done"' in all_markdown(at)  # progress stepper updated


def test_tailor_and_prep_need_a_key():
    at = upload_both(app())
    button(at, "analyze-btn").click().run()
    button(at, "tailor-btn").click().run()
    assert any("needs your API key" in e.value for e in at.error)
    at.number_input(key="prep-ctc").set_value(4160000)
    button(at, "prep-btn").click().run()
    assert any("needs your API key" in e.value for e in at.error)


def test_new_resume_clears_old_results():
    at = upload_both(app())
    button(at, "analyze-btn").click().run()
    at.file_uploader(key="up-cv").set_value(("other.txt", b"Product manager for six years at Acme Corp.", "text/plain"))
    at.run()
    assert not [b for b in at.button if b.key == "tailor-btn"]  # the old report is gone


def test_unsupported_and_empty_files_show_errors():
    at = app()
    at.file_uploader(key="up-cv").set_value(("resume.txt", b"   ", "text/plain"))
    at.run()
    assert any("No text could be found" in e.value for e in at.error)


def test_link_fetch_errors_are_shown(monkeypatch):
    at = app()
    at.text_input(key="jd-url").set_value("http://127.0.0.1/job")
    at.run()
    button(at, "fetch-btn").click().run()
    assert any("isn't a public website" in e.value for e in at.error)


def test_dollar_amounts_are_not_rendered_as_maths():
    from job_fit.prep import InterviewPrep, Question, SalaryFigure
    prep = InterviewPrep(
        company="Northwind", role="Senior PM", company_culture="Pays $170K-$240K globally.",
        current_trends=["(2026) Growth"], ratings=[], salary_data=[], market_band={}, focus_areas=[],
        current_ctc=150000, currency="USD", realistic=SalaryFigure(180000, "USD", "mid"),
        ambitious=SalaryFigure(220000, "USD", "top"),
        prepare_about={"from_job_description": ["Payments"], "industry": ["Fintech"], "company_focus": ["AI"]},
        mock_interview=[Question(l, f"{l} {i}?", "w", "t") for l, n in (("hard", 8), ("medium", 8), ("easy", 4))
                        for i in range(n)])
    at = st_testing.AppTest.from_file(APP, default_timeout=30)
    at.session_state["jd_text"], at.session_state["jd_source"] = JD.decode(), "job.txt"
    at.session_state["cv_text"], at.session_state["cv_source"] = CV.decode(), "resume.txt"
    from job_fit.analyzer import analyze
    at.session_state["fit"] = analyze(JD.decode(), CV.decode(), mode="offline")
    at.session_state["prep"] = prep
    at.run()
    assert not at.exception
    text = all_markdown(at)
    for heading in ("Company Culture:", "Current Trends:", "Prepare About:", "Mock Interview"):
        assert heading in text
    assert "\\$170K-\\$240K" in text
    labels = [m.label for m in at.metric]
    assert "Realistic Expected Salary" in labels and "Ambitious Expected Salary" in labels
    assert sum(e.label[:1] in "🔴🟠🟢" for e in at.expander) == 20


def test_tailored_resume_renders_with_score_change():
    from job_fit.analyzer import analyze
    from job_fit.tailor import Change, TailoredResume
    before = analyze(JD.decode(), CV.decode(), mode="offline")
    after = analyze(JD.decode(), CV.decode(), mode="offline")
    after.score = before.score + 20
    t = TailoredResume(text="# Alex Morgan\n## Summary\n- Product manager", new_numbers=["40%"],
                       changes=[Change("Summary", "", "Led with adoption", "Helps R2", ["R2"])],
                       add_if_true=[{"question": "Have you run A/B tests?"}], report=after,
                       warnings=["These figures aren't in your original resume: 40%."])
    at = st_testing.AppTest.from_file(APP, default_timeout=30)
    at.session_state["jd_text"], at.session_state["jd_source"] = JD.decode(), "job.txt"
    at.session_state["cv_text"], at.session_state["cv_source"] = CV.decode(), "resume.txt"
    at.session_state["fit"], at.session_state["tailored"] = before, t
    at.run()
    assert not at.exception
    text = all_markdown(at)
    assert "Your tailored resume" in text and f"{after.score:.0f}</span>" in text
    assert "Add these only if they're true" in text
    assert any("40%" in w.value for w in at.warning)
    # Download asks for a format, then offers the matching file
    fmt = at.radio(key="dl-format")
    assert fmt.options == ["Word document (.docx)", "PDF document (.pdf)"]
    assert at.get("download_button")
    fmt.set_value("PDF document (.pdf)").run()
    assert not at.exception and at.get("download_button")
