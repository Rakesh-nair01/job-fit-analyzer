"""Job Fit Analyzer: web app (Streamlit).

Flow: add the job (link or file) -> add your resume (file) -> Analyze fit -> Tailor resume -> Interview prep.

Cost and safety model:
- The owner's API key (Streamlit secret ANTHROPIC_API_KEY) is used ONLY for the fixed sample report,
  which is cached, so visitors never spend it.
- Everything else uses the visitor's own key, for one request at a time, never stored. Without a key,
  the fit analysis falls back to a free keyword baseline.
- Results stay on the page; the only download is the tailored resume (Word or PDF).
"""

from __future__ import annotations

import html
import os
import sys
from pathlib import Path

import streamlit as st

from job_fit.analyzer import analyze
from job_fit.fetch import FetchError, fetch_job_description
from job_fit.inputs import ALLOWED_TYPES, read_upload
from job_fit.models import FitReport, Priority, Status
from job_fit.prep import InterviewPrep, InterviewPrepper, format_money
from job_fit.scoring import verdict

ROOT = Path(__file__).parent
REPO_URL = "https://github.com/Rakesh-nair01/job-fit-analyzer"
LINKEDIN_URL = "https://linkedin.com/in/rakeshpnair"
MAX_CHARS = 20_000
CURRENCIES = ["INR", "USD", "EUR", "GBP"]
STATUS_NAME = {Status.MET: "Met", Status.PARTIAL: "Partial", Status.GAP: "Gap"}
RESULT_KEYS = ("fit", "tailored", "prep")

st.set_page_config(page_title="Job Fit Analyzer: know your fit before you apply", page_icon="🎯",
                   layout="wide", initial_sidebar_state="collapsed")

CSS = """
<style>
:root{--pine:#12372A;--pine-2:#1E5140;--fern:#2E7D5B;--fern-bg:#E3F1EA;--gold:#E9A23B;--gold-bg:#FCF1DE;
--berry:#B42343;--berry-bg:#F9E4E8;--mist:#F3F6F4;--line:#CFDBD4;--ink:#1C2421;--muted:#5B6B64;}
.block-container{max-width:1180px;padding-top:2.2rem;padding-bottom:4rem}
h1,h2,h3,h4{letter-spacing:-0.015em;color:var(--pine)}
.jfa-hero{padding:6px 0 18px}
.jfa-hero h1{font-size:clamp(2.1rem,4.4vw,3.4rem);line-height:1.04;margin:0 0 12px;font-weight:800}
.jfa-hero p{font-size:1.12rem;color:var(--muted);max-width:62ch;margin:0}
.jfa-steps{display:flex;gap:6px;margin:22px 0 22px;flex-wrap:wrap;list-style:none;padding:0}
.jfa-steps li{display:flex;align-items:center;gap:8px;padding:7px 14px 7px 8px;border-radius:999px;
background:#fff;border:1px solid var(--line);color:var(--muted);font-weight:600;font-size:.92rem;margin:0}
.jfa-steps li span{display:inline-grid;place-items:center;width:24px;height:24px;border-radius:50%;
background:var(--mist);color:var(--muted);font-size:.8rem}
.jfa-steps li.done{border-color:var(--fern);color:var(--pine)}
.jfa-steps li.done span{background:var(--fern);color:#fff}
.jfa-steps li.now{background:var(--pine);border-color:var(--pine);color:#fff}
.jfa-steps li.now span{background:var(--gold);color:var(--pine)}
.jfa-loaded{display:flex;gap:10px;align-items:baseline;padding:10px 14px;border-radius:10px;
background:var(--fern-bg);color:var(--pine);font-weight:600;margin:6px 0}
.jfa-loaded small{color:var(--fern);font-weight:500}
.jfa-score{display:flex;gap:28px;align-items:center;flex-wrap:wrap;padding:22px 26px;border-radius:18px;
background:var(--pine);color:#fff;margin:8px 0 18px}
.jfa-score svg{flex:none}
.jfa-score h3{color:#fff;margin:0 0 6px;font-size:1.5rem}
.jfa-score p{margin:0;color:#D5E3DC;max-width:58ch}
.jfa-counts{display:flex;gap:18px;margin-top:12px;flex-wrap:wrap}
.jfa-counts b{font-size:1.25rem;color:#fff;margin-right:4px}
.jfa-counts span{color:#D5E3DC}
.jfa-req{display:grid;grid-template-columns:86px 1fr;gap:14px;padding:14px 4px;border-bottom:1px solid var(--line)}
.jfa-chip{align-self:start;text-align:center;font-weight:700;font-size:.82rem;padding:4px 0;border-radius:999px}
.jfa-met .jfa-chip{background:var(--fern-bg);color:var(--fern)}
.jfa-partial .jfa-chip{background:var(--gold-bg);color:#9A5F06}
.jfa-gap .jfa-chip{background:var(--berry-bg);color:var(--berry)}
.jfa-req-text{font-weight:600;color:var(--ink)}
.jfa-pri{font-weight:500;color:var(--muted);font-size:.85rem;margin-left:6px}
.jfa-quote{margin:6px 0 0;padding:2px 0 2px 12px;border-left:3px solid var(--fern);color:var(--ink);font-size:.95rem}
.jfa-why{color:var(--muted);font-size:.9rem;margin-top:4px}
.jfa-callout{padding:14px 18px;border-radius:12px;background:var(--berry-bg);color:#6E1428;margin:4px 0 14px}
.jfa-callout b{color:var(--berry)}
.jfa-delta{display:flex;gap:16px;align-items:center;flex-wrap:wrap;padding:16px 20px;border-radius:14px;
background:var(--gold-bg);margin:10px 0 14px;color:var(--pine)}
.jfa-delta .big{font-family:inherit;font-size:2rem;font-weight:800}
.jfa-delta .arrow{font-size:1.6rem;color:#9A5F06}
.st-key-paper{background:#fff;border:1px solid var(--line);border-radius:6px;padding:34px 40px !important;
box-shadow:0 18px 40px -24px rgba(18,55,42,.35)}
.st-key-paper h1{font-size:1.7rem;margin-bottom:0}
.st-key-paper h2{font-size:1.05rem;border-bottom:2px solid var(--pine);padding-bottom:2px;margin-top:1.1rem}
.st-key-paper p,.st-key-paper li{font-size:.95rem}
[data-testid="stFileUploaderDropzone"]{border:1.5px dashed var(--fern);background:#fff}
.stButton button[kind="primary"]{background:var(--pine);border-color:var(--pine);font-weight:700;padding:.55rem 1.4rem}
.stButton button[kind="primary"]:hover{background:var(--pine-2);border-color:var(--pine-2)}
.stButton button:disabled,.stButton button[kind="primary"]:disabled{background:#DCE5E0 !important;
border-color:#DCE5E0 !important;color:#7A8A83 !important}
.st-key-card-job,.st-key-card-cv{background:#fff;border:1px solid var(--line);border-radius:16px;padding:22px 24px !important}
.st-key-card-job h4,.st-key-card-cv h4{margin-top:0;padding-top:0}
:focus-visible{outline:3px solid var(--gold) !important;outline-offset:2px}
[data-testid="stPopover"] button{border-color:var(--pine);color:var(--pine);font-weight:700}
.st-key-tailor-btn button,.st-key-prep-btn button{background:var(--gold) !important;border-color:var(--gold) !important;
color:var(--pine) !important;font-weight:700}
.st-key-tailor-btn button:hover,.st-key-prep-btn button:hover{filter:brightness(.95)}
.stTabs [data-baseweb="tab-highlight"]{background:var(--gold)}
.jfa-foot{color:var(--muted);font-size:.88rem;margin-top:40px}
@media (max-width:640px){.jfa-req{grid-template-columns:1fr;gap:6px}.jfa-chip{width:86px}
.jfa-score{padding:18px}.st-key-paper{padding:20px 18px !important}}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------- helpers
def esc(text) -> str:
    """Escape for HTML, and stop '$' being read as maths by Streamlit's Markdown."""
    return html.escape(str(text)).replace("$", "&#36;")


def md(text) -> str:
    """Make free text safe for st.markdown ('$170K-$240K' would otherwise render as maths)."""
    return str(text).replace("$", "\\$")


def owner_key() -> str | None:
    try:
        key = st.secrets.get("ANTHROPIC_API_KEY")
    except Exception:  # no secrets file configured
        key = None
    return key or os.environ.get("ANTHROPIC_API_KEY")


def sample(name: str) -> str:
    return (ROOT / "examples" / name).read_text(encoding="utf-8")


def client_for(key: str):
    import anthropic
    return anthropic.Anthropic(api_key=key)


def clear_results() -> None:
    for k in RESULT_KEYS:
        st.session_state.pop(k, None)


def set_input(kind: str, text: str, source: str, origin: str) -> None:
    """Store the job ('jd') or resume ('cv') text; new inputs make old results stale."""
    if st.session_state.get(f"{kind}_text") != text:
        clear_results()
    st.session_state[f"{kind}_text"] = text
    st.session_state[f"{kind}_source"] = source
    st.session_state[f"{kind}_origin"] = origin


def drop_input(kind: str) -> None:
    for suffix in ("text", "source", "origin"):
        st.session_state.pop(f"{kind}_{suffix}", None)
    clear_results()


def handle_upload(kind: str, upload) -> None:
    sig_key = f"sig-{kind}"
    if upload is None:
        if st.session_state.get(sig_key):  # the user removed the file
            st.session_state.pop(sig_key)
            if st.session_state.get(f"{kind}_origin") == "file":
                drop_input(kind)
        return
    signature = (upload.name, upload.size)
    if st.session_state.get(sig_key) == signature:
        return
    st.session_state[sig_key] = signature
    try:
        text = read_upload(upload.name, upload.getvalue())
    except Exception as exc:
        st.session_state.pop(sig_key)
        st.error(str(exc) if isinstance(exc, ValueError) else f"Couldn't read that file ({type(exc).__name__}).")
        return
    if len(text) > MAX_CHARS:
        st.error(f"That file has {len(text):,} characters of text; the limit is {MAX_CHARS:,}.")
        return
    set_input(kind, text, upload.name, "file")


def loaded_badge(kind: str, noun: str) -> None:
    text = st.session_state.get(f"{kind}_text")
    if not text:
        return
    words = len(text.split())
    st.markdown(f'<div class="jfa-loaded">✓ {esc(st.session_state[f"{kind}_source"])}'
                f'<small>{words:,} words</small></div>', unsafe_allow_html=True)
    with st.expander(f"Check the {noun} text we read"):
        with st.container(height=260):
            st.text(text)


def stepper() -> None:
    ss = st.session_state
    done = [bool(ss.get("jd_text")), bool(ss.get("cv_text")), "fit" in ss, "tailored" in ss, "prep" in ss]
    labels = ["Add the job", "Add your resume", "See your fit", "Tailor your resume", "Prepare for the interview"]
    current = next((i for i, d in enumerate(done) if not d), None)
    items = []
    for i, (label, is_done) in enumerate(zip(labels, done)):
        cls = "done" if is_done else ("now" if i == current else "")
        mark = "✓" if is_done else str(i + 1)
        items.append(f'<li class="{cls}"><span>{mark}</span>{label}</li>')
    st.markdown(f'<ol class="jfa-steps" aria-label="Your progress">{"".join(items)}</ol>', unsafe_allow_html=True)


def score_ring(score: float) -> str:
    color = "#2E7D5B" if score >= 75 else "#E9A23B" if score >= 55 else "#E0526E"
    circ = 2 * 3.14159 * 52
    filled = circ * max(0.0, min(score, 100)) / 100
    return (f'<svg width="132" height="132" viewBox="0 0 132 132" role="img" aria-label="Fit score {score:.0f} out of 100">'
            f'<circle cx="66" cy="66" r="52" fill="none" stroke="rgba(255,255,255,.14)" stroke-width="12"/>'
            f'<circle cx="66" cy="66" r="52" fill="none" stroke="{color}" stroke-width="12" stroke-linecap="round" '
            f'stroke-dasharray="{filled:.1f} {circ:.1f}" transform="rotate(-90 66 66)"/>'
            f'<text x="66" y="72" text-anchor="middle" font-size="34" font-weight="800" fill="#fff">{score:.0f}</text>'
            f'<text x="66" y="92" text-anchor="middle" font-size="12" fill="#D5E3DC">out of 100</text></svg>')


# ---------------------------------------------------------------- report views
def render_report(report: FitReport, show_next_steps: bool = True) -> None:
    met = sum(a.status == Status.MET for a in report.assessments)
    partial = sum(a.status == Status.PARTIAL for a in report.assessments)
    gap = sum(a.status == Status.GAP for a in report.assessments)
    mode = "Claude analysis" if report.mode == "llm" else "Keyword baseline (add an API key for the AI analysis)"
    st.markdown(
        f'<div class="jfa-score">{score_ring(report.score)}<div>'
        f'<h3>{esc(verdict(report.score, len(report.knockouts)).split(":")[0])}</h3>'
        f'<p>{esc(verdict(report.score, len(report.knockouts)).split(":", 1)[-1].strip().capitalize())}</p>'
        f'<div class="jfa-counts"><div><b>{met}</b><span>met</span></div><div><b>{partial}</b><span>partly met</span></div>'
        f'<div><b>{gap}</b><span>gaps</span></div><div><span>{esc(mode)}</span></div></div></div></div>',
        unsafe_allow_html=True)
    if report.knockouts:
        items = "".join(f"<li>{esc(k)}</li>" for k in report.knockouts)
        st.markdown(f'<div class="jfa-callout"><b>Must-haves your resume doesn\'t show.</b> Screeners often reject on '
                    f'these:<ul style="margin:6px 0 0">{items}</ul></div>', unsafe_allow_html=True)
    rows = []
    for a in report.assessments:
        cls = {Status.MET: "jfa-met", Status.PARTIAL: "jfa-partial", Status.GAP: "jfa-gap"}[a.status]
        pri = "must-have" if a.requirement.priority == Priority.MUST else "nice to have"
        quotes = "".join(f'<div class="jfa-quote">“{esc(q)}”</div>' for q in a.evidence)
        why = a.rationale + ("" if a.verified else " (Evidence that couldn't be found in the resume was removed.)")
        rows.append(f'<div class="jfa-req {cls}"><div class="jfa-chip">{STATUS_NAME[a.status]}</div><div>'
                    f'<div class="jfa-req-text">{esc(a.requirement.text)}<span class="jfa-pri">{pri}</span></div>'
                    f'{quotes}<div class="jfa-why">{esc(why)}</div></div></div>')
    st.markdown("#### Requirement by requirement")
    st.markdown("".join(rows), unsafe_allow_html=True)
    steps = [a for a in report.assessments if a.status != Status.MET and a.suggestion]
    if show_next_steps and steps:
        st.markdown("#### Honest next steps")
        for a in steps:
            st.markdown(f"- **{md(a.requirement.text)}** · {md(a.suggestion)}")


@st.cache_data(show_spinner=False, max_entries=20)
def export_resume(text: str, fmt: str) -> bytes:
    from job_fit.export import to_docx, to_pdf
    return to_docx(text) if fmt == "docx" else to_pdf(text)


def download_tailored(text: str) -> None:
    """Download button for the tailored resume; asks Word or PDF first."""
    from job_fit.export import file_stem
    with st.popover("Download tailored resume", icon=":material/download:"):
        choice = st.radio("Choose a format", ["Word document (.docx)", "PDF document (.pdf)"], key="dl-format",
                          help="Word is best if you want to edit it further; PDF keeps the layout fixed.")
        fmt = "docx" if choice.startswith("Word") else "pdf"
        mime = ("application/vnd.openxmlformats-officedocument.wordprocessingml.document" if fmt == "docx"
                else "application/pdf")
        try:
            data = export_resume(text, fmt)
        except Exception as exc:
            print(f"[export] {fmt}: {type(exc).__name__}: {exc}", file=sys.stderr)
            st.error(f"Couldn't create the {fmt.upper()} file. Try the other format.")
            return
        st.download_button(f"Download .{fmt}", data, file_name=f"{file_stem(text)}.{fmt}", mime=mime,
                           type="primary", key="dl-tailored", icon=":material/download:", width="stretch")
        st.caption("Check every line before you send it: you're the one who'll be asked about it in the interview.")


def render_tailored(t, before: FitReport) -> None:
    st.markdown("### Your tailored resume")
    if t.report:
        st.markdown(f'<div class="jfa-delta"><span class="big">{before.score:.0f}</span><span class="arrow">→</span>'
                    f'<span class="big">{t.report.score:.0f}</span><span>fit score, re-checked against the same '
                    f'{len(before.assessments)} requirements. Every change uses facts already in your resume.</span></div>',
                    unsafe_allow_html=True)
    for w in t.warnings:
        st.warning(md(w))
    left, right = st.columns([3, 2], gap="large")
    with left:
        download_tailored(t.text)
        with st.container(key="paper"):
            st.markdown(md(t.text))
    with right:
        st.markdown("#### What changed and why")
        for c in t.changes:
            with st.expander(f"{c.section or 'Change'}: {c.reason[:70]}{'…' if len(c.reason) > 70 else ''}"):
                if c.before:
                    st.markdown(f"**Before:** {md(c.before)}")
                st.markdown(f"**After:** {md(c.after)}")
                st.caption(md(c.reason))
        if t.add_if_true:
            st.markdown("#### Add these only if they're true")
            st.caption("Your resume doesn't show these. If you have the experience, add it in your own words.")
            for a in t.add_if_true:
                st.markdown(f"- {md(a.get('question', ''))}")
        if t.report and t.report.knockouts:
            st.markdown("#### Still missing")
            for k in t.report.knockouts:
                st.markdown(f"- {md(k)}")


def render_prep(prep: InterviewPrep) -> None:
    st.markdown(f"### Interview prep: {md(prep.role or 'this role')} at {md(prep.company)}")
    for note in prep.warnings:
        st.warning(md(note))

    culture, trends = st.columns(2, gap="large")
    with culture:
        st.markdown("#### Company Culture:")
        st.write(md(prep.company_culture or "No reliable information found."))
        if prep.ratings:
            cols = st.columns(min(3, len(prep.ratings)))
            for col, r in zip(cols, prep.ratings[:3]):
                col.metric(str(r.get("site", "Reviews")), str(r.get("rating", "—")),
                           f"{r['reviews']} reviews" if r.get("reviews") else None, delta_color="off")
    with trends:
        st.markdown("#### Current Trends:")
        st.markdown("\n".join(f"- {md(t)}" for t in prep.current_trends) or "No recent trends found.")

    st.markdown("#### What to ask for")
    c0, c1, c2 = st.columns(3)
    c0.metric("Your current CTC", format_money(prep.current_ctc, prep.currency))
    for col, label, fig in ((c1, "Realistic Expected Salary", prep.realistic),
                            (c2, "Ambitious Expected Salary", prep.ambitious)):
        if fig:
            uplift = (f"{(fig.amount / prep.current_ctc - 1) * 100:+.0f}% vs current"
                      if prep.current_ctc and fig.currency == prep.currency else None)
            col.metric(label, format_money(fig.amount, fig.currency), uplift)
            col.caption(md(fig.rationale))
        else:
            col.metric(label, "—")
    if prep.salary_data:
        with st.expander("Salary data we found"):
            for s in prep.salary_data:
                st.markdown(f"- **{md(s.get('role', ''))}** ({md(s.get('location', ''))}): {md(s.get('amount', ''))} · "
                            f"{md(s.get('source', ''))}")
            if prep.market_band.get("basis"):
                st.caption(md(f"How the range was worked out: {prep.market_band['basis']}"))

    st.markdown("#### Prepare About:")
    cols = st.columns(3, gap="large")
    for col, (k, title) in zip(cols, (("from_job_description", "From the job description"),
                                      ("industry", "The industry"), ("company_focus", "The company's focus"))):
        col.markdown(f"**{title}**\n\n" + "\n".join(f"- {md(i)}" for i in prep.prepare_about.get(k, [])))

    st.markdown("#### Mock Interview")
    counts = {lvl: sum(q.difficulty == lvl for q in prep.mock_interview) for lvl in ("hard", "medium", "easy")}
    st.caption(f"{len(prep.mock_interview)} questions: {counts['hard']} hard, {counts['medium']} medium, "
               f"{counts['easy']} easy. Answer out loud first, then open a question for why it's asked and a tip.")
    tabs = st.tabs([f"Hard ({counts['hard']})", f"Medium ({counts['medium']})", f"Easy ({counts['easy']})"])
    for tab, (level, icon) in zip(tabs, (("hard", "🔴"), ("medium", "🟠"), ("easy", "🟢"))):
        with tab:
            for i, q in enumerate([q for q in prep.mock_interview if q.difficulty == level], 1):
                with st.expander(f"{icon} {i}. {q.question}"):
                    st.markdown(f"**Why it's asked:** {md(q.why_asked)}\n\n**Tip:** {md(q.answer_tip)}")

    if prep.sources:
        with st.expander(f"Sources ({len(prep.sources)})"):
            st.markdown("\n".join(f"- [{md(s['title'])}]({s['url']})" for s in prep.sources[:30]))


@st.cache_data(show_spinner=False)
def baseline_showcase() -> FitReport:
    return analyze(sample("sample_job_description.txt"), sample("sample_resume.txt"), mode="offline")


@st.cache_data(show_spinner=False)
def ai_showcase() -> FitReport:
    """Claude analysis of the fixed sample, using the owner's key. Failures raise and are not cached."""
    return analyze(sample("sample_job_description.txt"), sample("sample_resume.txt"), mode="llm",
                   client=client_for(owner_key()))


# ---------------------------------------------------------------- page
st.markdown('<div class="jfa-hero"><h1>Know your fit before you apply.</h1>'
            '<p>Add a job and your resume. Every requirement is checked against what your resume actually says, '
            'with the evidence quoted. Then tailor your resume honestly and get ready for the interview.</p></div>',
            unsafe_allow_html=True)

analyze_tab, sample_tab, how_tab = st.tabs(["Check my fit", "See a sample report", "How it works"])

with analyze_tab:
    stepper_slot = st.empty()  # filled at the end, once this run's inputs and results are known
    job_col, cv_col = st.columns(2, gap="medium")
    with job_col.container(key="card-job"):
        st.markdown("#### The job")
        link_tab, file_tab = st.tabs(["Paste a link", "Upload a file"])
        with link_tab:
            url = st.text_input("Link to the job posting", key="jd-url", placeholder="https://…",
                                help="Works with most company career pages, Greenhouse and Lever. LinkedIn and "
                                     "Indeed block automated reading: save those as PDF and upload instead.")
            if st.button("Get job description", key="fetch-btn", disabled=not url.strip()):
                with st.spinner("Reading the job posting…"):
                    try:
                        title, text = fetch_job_description(url)
                        set_input("jd", text[:MAX_CHARS], title or "Job description", "link")
                    except FetchError as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        print(f"[fetch] {type(exc).__name__}: {exc}", file=sys.stderr)
                        st.error("Couldn't read that page. Save it as PDF and upload it instead.")
        with file_tab:
            handle_upload("jd", st.file_uploader("Job description file", type=ALLOWED_TYPES, key="up-jd",
                                                 help="PDF, Word (.docx or .doc), .txt or .md"))
        loaded_badge("jd", "job description")
    with cv_col.container(key="card-cv"):
        st.markdown("#### Your resume")
        handle_upload("cv", st.file_uploader("Resume file", type=ALLOWED_TYPES, key="up-cv",
                                             help="PDF, Word (.docx or .doc), .txt or .md. Processed for this "
                                                  "session only, never saved."))
        loaded_badge("cv", "resume")

    jd_text = st.session_state.get("jd_text", "")
    resume_text = st.session_state.get("cv_text", "")
    ready = bool(jd_text and resume_text)

    key_col, btn_col = st.columns([3, 1], vertical_alignment="bottom")
    visitor_key = key_col.text_input(
        "Your Claude API key (optional for the fit check; needed to tailor and prepare)", type="password", key="api-key",
        placeholder="sk-ant-…",
        help="Get one at console.anthropic.com. Used only for your requests in this session and never stored. "
             "Without a key, the fit check uses a free keyword baseline.").strip()
    analyze_clicked = btn_col.button("Analyze fit", type="primary", key="analyze-btn", disabled=not ready,
                                     width="stretch")
    if not ready:
        st.caption("Add the job and your resume to start.")

    if analyze_clicked:
        try:
            with st.spinner("Checking every requirement against your resume…"):
                if visitor_key:
                    report = analyze(jd_text, resume_text, mode="llm", client=client_for(visitor_key))
                else:
                    report = analyze(jd_text, resume_text, mode="offline")
            st.session_state.pop("tailored", None)
            st.session_state["fit"] = report
        except Exception as exc:
            st.session_state.pop("fit", None)
            print(f"[fit] {type(exc).__name__}: {exc}", file=sys.stderr)
            st.error(f"The analysis failed ({type(exc).__name__}). Check your API key and try again.")

    report = st.session_state.get("fit")
    if report is not None:
        st.divider()
        if not report.assessments:
            st.warning("No requirements were found in this job description. Check that the text we read "
                       "(above) is the job posting, or add an API key for the AI analysis.")
        else:
            render_report(report)

            # ---------------- Tailor resume
            st.divider()
            if st.button("Tailor my resume", key="tailor-btn",
                         help="Rewrites your resume for this job using only facts it already contains, then "
                              "re-checks the fit score."):
                if not visitor_key:
                    st.error("Tailoring uses Claude, so it needs your API key (the box above).")
                else:
                    try:
                        from job_fit.tailor import ResumeTailor
                        base = report
                        with st.spinner("Tailoring your resume and re-checking the fit… (about a minute)"):
                            if base.mode != "llm":  # tailor against the accurate analysis, not the keyword one
                                base = analyze(jd_text, resume_text, mode="llm", client=client_for(visitor_key))
                                st.session_state["fit"] = base
                            st.session_state["tailored"] = ResumeTailor(client=client_for(visitor_key)).tailor(
                                jd_text, resume_text, base)
                        st.rerun()
                    except Exception as exc:
                        st.session_state.pop("tailored", None)
                        print(f"[tailor] {type(exc).__name__}: {exc}", file=sys.stderr)
                        st.error(f"Tailoring failed ({type(exc).__name__}). Check your API key and try again.")
            else:
                st.caption("Rewrites your resume for this job using only facts already in it, and shows the new score.")
            if "tailored" in st.session_state:
                render_tailored(st.session_state["tailored"], st.session_state["fit"])

            # ---------------- Interview prep
            st.divider()
            st.markdown("### Get ready for the interview")
            st.markdown("Researches the company online, then gives you its **Company Culture** and **Current Trends**, "
                        "a **Realistic** and an **Ambitious Expected Salary**, topics to **Prepare About**, and a "
                        "20-question **Mock Interview**. Needs your API key; takes about a minute.")
            p1, p2, p3, p4 = st.columns([2, 2, 1, 2])
            company = p1.text_input("Company", key="prep-company", placeholder="Detected from the job if blank")
            ctc = p2.number_input("Your current yearly pay (CTC)", min_value=0.0, step=100000.0, format="%.0f",
                                  key="prep-ctc", help="Total yearly compensation, e.g. 4160000 for ₹41.6 lakh.")
            currency = p3.selectbox("Currency", CURRENCIES, key="prep-currency")
            location = p4.text_input("Your location", key="prep-location", placeholder="e.g. Bengaluru, India")
            if st.button("Prepare me for the interview", key="prep-btn"):
                if not visitor_key:
                    st.error("Interview prep searches the web with Claude, so it needs your API key (the box above).")
                elif ctc <= 0:
                    st.error("Enter your current yearly pay so the salary advice is based on it.")
                else:
                    try:
                        with st.spinner("Researching the company and preparing your interview kit…"):
                            st.session_state["prep"] = InterviewPrepper(client=client_for(visitor_key)).prepare(
                                jd_text, resume_text, ctc, currency, company.strip(), location.strip())
                    except Exception as exc:
                        st.session_state.pop("prep", None)
                        print(f"[prep] failed: {type(exc).__name__}: {exc}", file=sys.stderr)
                        st.error(f"Interview prep failed ({type(exc).__name__}). Check your API key and try again.")
            if "prep" in st.session_state:
                render_prep(st.session_state["prep"])

    with stepper_slot.container():
        stepper()

with sample_tab:
    st.markdown("A fictional job and a fictional resume, so you can see what you'll get.")
    baseline_report = baseline_showcase()
    ai_report, ai_error = None, None
    if owner_key():
        with st.spinner("Loading the sample report…"):
            try:
                ai_report = ai_showcase()
            except Exception as exc:  # shown by type only; details go to the server log
                ai_error = type(exc).__name__
                print(f"[showcase] Claude analysis failed: {type(exc).__name__}: {exc}", file=sys.stderr)
    if ai_report:
        render_report(ai_report)
        st.info(f"The free keyword baseline scores the same resume **{baseline_report.score:.0f}/100**. It can't tell "
                "that “improved product adoption 35%” meets an adoption requirement; the AI analysis can.")
    else:
        if ai_error:
            st.warning(f"The AI sample couldn't load right now ({ai_error}), so this shows the keyword baseline.")
        else:
            st.info("Showing the free keyword baseline.")
        render_report(baseline_report)
    with st.expander("See the sample job description and resume"):
        a, b = st.columns(2)
        a.text(sample("sample_job_description.txt"))
        b.text(sample("sample_resume.txt"))

with how_tab:
    st.markdown("""
#### The fit check
1. **Read the requirements.** Claude lists each requirement in the job and marks it *must-have* or *nice to have*.
2. **Find the evidence.** For each one, Claude decides *Met*, *Partial* or *Gap* and has to quote your resume word for word.
3. **Check every quote.** Code looks for each quote in your resume. Anything it can't find is thrown out and the
   requirement is downgraded, so the AI can't talk its way to a "Met".
4. **Score.** Must-haves count double. Missing must-haves are flagged, because screeners often reject on them.

#### Tailoring your resume
Claude rewrites your resume for the job: the strongest evidence first, the job's own words where they truly
describe what you did. It may not add employers, titles, tools, numbers or achievements. Code then checks that
every figure in the new version already appears in your original, flags any that don't, and re-scores the new
version against the same requirements, so the before and after scores are comparable. Anything the job wants
that your resume doesn't show is listed as a question for you, never written in.

#### Interview prep
Claude searches the web for employee reviews, recent news and salary data, keeps the source links, and turns
that into salary guidance, reading topics and a mock interview. Code puts the two salary figures in order,
flags one below your current pay, and makes sure you get 8 hard, 8 medium and 4 easy questions.

#### Your data
Your files and API key are used only for your requests in this browser session. Nothing is saved.
""")

st.markdown(f'<div class="jfa-foot">Built by <a href="{LINKEDIN_URL}">Rakesh Nair</a> · '
            f'<a href="{REPO_URL}">Source code</a> · Your files and key are never stored.</div>',
            unsafe_allow_html=True)
