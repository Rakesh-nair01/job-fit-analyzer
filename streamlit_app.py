"""Web demo for job-fit-analyzer (Streamlit).

Cost and safety model:
- The owner's API key (Streamlit secret ANTHROPIC_API_KEY) is used ONLY to analyse the
  fixed sample in the Showcase tab, and the result is cached, so visitors never spend it.
- "Try it yourself" uses the visitor's own key if they enter one (never stored), or the
  free offline baseline otherwise.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from job_fit.analyzer import analyze
from job_fit.inputs import read_upload
from job_fit.models import FitReport, Status
from job_fit.report import to_markdown
from job_fit.scoring import verdict

ROOT = Path(__file__).parent
REPO_URL = "https://github.com/Rakesh-nair01/job-fit-analyzer"
LINKEDIN_URL = "https://linkedin.com/in/rakeshpnair"
MAX_CHARS = 20_000
STATUS_LABEL = {Status.MET: "✅ Met", Status.PARTIAL: "🟡 Partial", Status.GAP: "❌ Gap"}

st.set_page_config(page_title="Job Fit Analyzer", page_icon="🎯", layout="wide")


def owner_key() -> str | None:
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY")
    except Exception:  # no secrets file configured
        key = None
    return key or os.environ.get("ANTHROPIC_API_KEY")


def sample(name: str) -> str:
    return (ROOT / "examples" / name).read_text(encoding="utf-8")


@st.cache_data(show_spinner=False)
def baseline_showcase() -> FitReport:
    return analyze(sample("sample_job_description.txt"), sample("sample_resume.txt"), mode="offline")


@st.cache_data(show_spinner=False)
def ai_showcase() -> FitReport:
    """Claude analysis of the fixed sample, using the owner's key. Failures raise and are not cached."""
    import anthropic
    return analyze(sample("sample_job_description.txt"), sample("sample_resume.txt"), mode="llm",
                   client=anthropic.Anthropic(api_key=owner_key()))


def render(report: FitReport, key: str) -> None:
    met = sum(a.status == Status.MET for a in report.assessments)
    partial = sum(a.status == Status.PARTIAL for a in report.assessments)
    gap = sum(a.status == Status.GAP for a in report.assessments)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Fit score", f"{report.score:.0f}/100")
    c2.metric("Met", met)
    c3.metric("Partial", partial)
    c4.metric("Gaps", gap)
    st.markdown(f"**{verdict(report.score, len(report.knockouts))}**")
    if report.knockouts:
        st.warning("**Must-have gaps (likely screening risks):**\n\n" +
                   "\n".join(f"- {k}" for k in report.knockouts))
    rows = [{
        "#": a.requirement.id,
        "Requirement": a.requirement.text,
        "Priority": a.requirement.priority.value,
        "Status": STATUS_LABEL[a.status],
        "Evidence from resume": " | ".join(f"“{q}”" for q in a.evidence) or "—",
        "Why": a.rationale + ("" if a.verified else " (unverifiable evidence removed)"),
    } for a in report.assessments]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    steps = [a for a in report.assessments if a.status != Status.MET and a.suggestion]
    if steps:
        with st.expander("Honest next steps"):
            for a in steps:
                st.markdown(f"- **{a.requirement.id}** ({STATUS_LABEL[a.status]}): {a.suggestion}")
    st.download_button("Download report (Markdown)", to_markdown(report),
                       file_name="job_fit_report.md", key=f"dl-{key}")


def text_input_with_upload(label: str, key: str) -> str:
    upload = st.file_uploader(f"Upload {label.lower()} (.txt, .md, .pdf)", type=["txt", "md", "pdf"],
                              key=f"up-{key}")
    text = ""
    if upload is not None:
        try:
            text = read_upload(upload.name, upload.getvalue())
        except Exception as exc:  # unreadable file
            st.error(f"Could not read that file: {exc}")
    return st.text_area(f"…or paste the {label.lower()}", value=text, height=260, key=f"txt-{key}")


# ---------------------------------------------------------------- layout
st.title("🎯 Job Fit Analyzer")
st.markdown(
    "Scores a resume against a job description, requirement by requirement, and **refuses to "
    "credit experience the resume doesn't show**: every piece of evidence must be a verbatim quote, "
    f"checked in code. [Source code]({REPO_URL}) · Built by [Rakesh Nair]({LINKEDIN_URL})")

showcase, try_it, how = st.tabs(["Showcase", "Try it yourself", "How it works"])

with showcase:
    st.caption("A fictional job description and a fictional resume, analysed by the tool.")
    baseline_report = baseline_showcase()
    ai_report, ai_error = None, None
    if owner_key():
        with st.spinner("Loading the Claude analysis…"):
            try:
                ai_report = ai_showcase()
            except Exception as exc:  # shown to visitors by type only; details go to the server log
                ai_error = type(exc).__name__
                print(f"[showcase] Claude analysis failed: {type(exc).__name__}: {exc}", file=sys.stderr)
    if ai_report:
        st.subheader("Claude analysis (AI mode)")
        render(ai_report, "ai")
        st.info(f"For comparison, the keyword-only baseline scores this candidate "
                f"**{baseline_report.score:.0f}/100**. It can't see that, for example, "
                "“improved product adoption 35%” meets an adoption requirement.")
    else:
        if ai_error:
            st.warning(f"The Claude analysis couldn't load right now ({ai_error}), so this shows the "
                       "offline keyword baseline instead.")
        else:
            st.info("Showing the offline keyword baseline. The Claude analysis appears here once the "
                    "owner's API key is configured.")
        render(baseline_report, "base")
    with st.expander("See the sample job description and resume"):
        a, b = st.columns(2)
        a.text(sample("sample_job_description.txt"))
        b.text(sample("sample_resume.txt"))

with try_it:
    st.markdown("Paste or upload a job description and a resume. Text is processed for this request "
                "only and isn't saved. Don't upload anyone's resume without their permission.")
    left, right = st.columns(2)
    with left:
        jd_text = text_input_with_upload("Job description", "jd")
    with right:
        resume_text = text_input_with_upload("Resume", "cv")
    visitor_key = st.text_input(
        "Your Anthropic API key (optional, for the full AI analysis)", type="password",
        help="Used for this request only and never stored. Without a key, the free keyword baseline runs.")
    if st.button("Analyze fit", type="primary"):
        if not jd_text.strip() or not resume_text.strip():
            st.error("Please provide both a job description and a resume.")
        elif len(jd_text) > MAX_CHARS or len(resume_text) > MAX_CHARS:
            st.error(f"Each text must be under {MAX_CHARS:,} characters.")
        else:
            try:
                with st.spinner("Analysing…"):
                    if visitor_key.strip():
                        import anthropic
                        report = analyze(jd_text, resume_text, mode="llm",
                                         client=anthropic.Anthropic(api_key=visitor_key.strip()))
                    else:
                        report = analyze(jd_text, resume_text, mode="offline")
                        st.info("No API key entered, so this used the keyword baseline. Add a key "
                                "for the much more accurate Claude analysis.")
                if not report.assessments:
                    st.warning("No requirements were found. Make sure the job description lists "
                               "requirements as bullet points under a heading such as 'Requirements'.")
                else:
                    render(report, "try")
            except Exception as exc:
                st.error(f"The analysis failed: {type(exc).__name__}. Check the API key and try again.")

with how:
    st.markdown("""
1. **Extract requirements.** Claude lists each requirement in the posting and tags it *must* or *preferred*.
2. **Assess fit.** For each requirement, Claude decides *Met*, *Partial* or *Gap* and must back it with
   **verbatim quotes** from the resume.
3. **Verify evidence.** Code checks every quote against the resume text. Quotes that can't be found are
   discarded and the requirement is downgraded, so the model can't talk its way to a "Met".
4. **Score.** Must-haves count double; must-have gaps are flagged as likely screening risks.

The offline mode is a simple keyword baseline that runs without an API key. It is far less accurate,
and it's included so anyone can try the tool and to show what the AI adds.
""")
    st.markdown(f"Full write-up, design decisions and tests: [{REPO_URL}]({REPO_URL})")
