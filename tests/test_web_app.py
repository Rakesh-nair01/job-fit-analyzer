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
