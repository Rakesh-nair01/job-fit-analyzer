"""Interview prep: company culture, current trends, salary guidance, topics and a mock interview.

Two Claude calls:
1. Research (with Anthropic's server-side web search): reviews, trends, salary data, focus areas.
2. Synthesis (no tools): salary figures, "Prepare About" topics and a 20-question mock interview.

Code then checks the output: salary figures are positive and ordered, figures below the current CTC
are flagged, and the mock interview is held to 8 hard / 8 medium / 4 easy questions.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from importlib import resources

from .llm import DEFAULT_MODEL, _parse_json

QUOTA = {"hard": 8, "medium": 8, "easy": 4}
SEARCH_TOOL_VERSIONS = ("web_search_20260318", "web_search_20250305")
CURRENCY_SYMBOL = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}


@dataclass
class SalaryFigure:
    amount: float
    currency: str
    rationale: str = ""


@dataclass
class Question:
    difficulty: str
    question: str
    why_asked: str = ""
    answer_tip: str = ""


@dataclass
class InterviewPrep:
    company: str
    role: str
    company_culture: str
    current_trends: list[str]
    ratings: list[dict]
    salary_data: list[dict]
    market_band: dict
    focus_areas: list[str]
    current_ctc: float
    currency: str
    realistic: SalaryFigure | None
    ambitious: SalaryFigure | None
    prepare_about: dict[str, list[str]]
    mock_interview: list[Question]
    sources: list[dict] = field(default_factory=list)  # {"title", "url"}
    warnings: list[str] = field(default_factory=list)
    web_search_used: bool = True


def _prompt(name: str) -> str:
    return resources.files("job_fit.prompts").joinpath(name).read_text(encoding="utf-8")


def format_money(amount: float | None, currency: str) -> str:
    if amount is None:
        return "—"
    currency = (currency or "").upper()
    if currency == "INR":
        if amount >= 1e7:
            return f"₹{amount / 1e7:.2f} crore"
        return f"₹{amount / 1e5:.1f} lakh"
    return f"{CURRENCY_SYMBOL.get(currency, currency + ' ')}{amount:,.0f}"


def _to_number(value) -> float | None:
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    if isinstance(value, str):
        digits = "".join(ch for ch in value if ch.isdigit() or ch == ".")
        try:
            number = float(digits)
        except ValueError:
            return None
        return number if number > 0 else None
    return None


def _salary(raw, currency: str) -> SalaryFigure | None:
    if not isinstance(raw, dict):
        return None
    amount = _to_number(raw.get("amount"))
    if amount is None:
        return None
    return SalaryFigure(amount=amount, currency=(raw.get("currency") or currency).upper(),
                        rationale=str(raw.get("rationale", "")).strip())


def check_salaries(realistic, ambitious, current_ctc: float, currency: str) -> tuple:
    """Order the figures, and return warnings a person should see."""
    warnings = []
    if realistic and ambitious and realistic.amount > ambitious.amount:
        realistic, ambitious = ambitious, realistic
    for label, fig in (("Realistic", realistic), ("Ambitious", ambitious)):
        if fig is None:
            warnings.append(f"{label} Expected Salary could not be derived.")
        elif fig.currency != currency.upper():
            warnings.append(f"{label} Expected Salary is in {fig.currency}, not {currency.upper()}.")
        elif current_ctc and fig.amount < current_ctc:
            warnings.append(f"{label} Expected Salary ({format_money(fig.amount, fig.currency)}) is below "
                            f"your current CTC ({format_money(current_ctc, currency)}).")
    return realistic, ambitious, warnings


def normalise_questions(raw: list) -> tuple[list[Question], dict[str, int]]:
    """Keep at most the quota per difficulty; return the questions and how many are still missing."""
    buckets: dict[str, list[Question]] = {k: [] for k in QUOTA}
    seen = set()
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        level = str(item.get("difficulty", "")).strip().lower()
        text = str(item.get("question", "")).strip()
        if level not in buckets or not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        if len(buckets[level]) < QUOTA[level]:
            buckets[level].append(Question(level, text, str(item.get("why_asked", "")).strip(),
                                           str(item.get("answer_tip", "")).strip()))
    missing = {k: QUOTA[k] - len(v) for k, v in buckets.items() if len(v) < QUOTA[k]}
    return buckets["hard"] + buckets["medium"] + buckets["easy"], missing


def _text_and_sources(reply) -> tuple[str, list[dict]]:
    text, sources = [], []
    for block in reply.content:
        kind = getattr(block, "type", "")
        if kind == "text":
            text.append(block.text)
            for cite in getattr(block, "citations", None) or []:
                url = getattr(cite, "url", None)
                if url:
                    sources.append({"title": getattr(cite, "title", "") or url, "url": url})
        elif kind == "web_search_tool_result":
            content = getattr(block, "content", None)
            if isinstance(content, list):
                for result in content:
                    url = getattr(result, "url", None)
                    if url:
                        sources.append({"title": getattr(result, "title", "") or url, "url": url})
    return "".join(text), sources


def _dedupe(sources: list[dict]) -> list[dict]:
    seen, out = set(), []
    for s in sources:
        url = s.get("url", "")
        if url and url not in seen and url.startswith("http"):
            seen.add(url)
            out.append({"title": s.get("title") or url, "url": url})
    return out


class InterviewPrepper:
    def __init__(self, model: str = DEFAULT_MODEL, client=None, max_searches: int = 8):
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        self.client = client
        self.model = model
        self.max_searches = max_searches

    # ------------------------------------------------------------ research (web search)
    def _research_call(self, user: str, tool_type: str | None) -> tuple[str, list[dict]]:
        kwargs = dict(model=self.model, max_tokens=8000, system=_prompt("company_research.txt"),
                      messages=[{"role": "user", "content": user}])
        if tool_type:
            kwargs["tools"] = [{"type": tool_type, "name": "web_search", "max_uses": self.max_searches}]
        messages = kwargs["messages"]
        text, sources = "", []
        for _ in range(4):  # server tools can pause a long turn; continue it a few times
            reply = self.client.messages.create(**kwargs)
            part, found = _text_and_sources(reply)
            text += part
            sources += found
            if getattr(reply, "stop_reason", "") != "pause_turn":
                break
            messages = messages + [{"role": "assistant", "content": reply.content}]
            kwargs["messages"] = messages
        return text, sources

    def research(self, job_description: str, company: str, location: str, currency: str) -> tuple[dict, list[dict], bool]:
        user = (f"<company>{company or 'Identify it from the job description'}</company>\n"
                f"<candidate_location>{location or 'Not given'}</candidate_location>\n"
                f"<candidate_currency>{currency}</candidate_currency>\n"
                f"<job_description>\n{job_description}\n</job_description>")
        last_error = None
        for tool_type in SEARCH_TOOL_VERSIONS:
            try:
                text, sources = self._research_call(user, tool_type)
            except Exception as exc:  # unsupported tool version, or search disabled for the key
                last_error = exc
                print(f"[prep] research with {tool_type} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
                continue
            return self._as_json(text), _dedupe(sources), True
        # Last resort: the model's own knowledge, clearly labelled as unsourced.
        print(f"[prep] continuing without web search after: {last_error!r}", file=sys.stderr)
        text, _ = self._research_call(user + "\n\nWeb search is unavailable. Use only what you reliably "
                                      "know, and say clearly where information may be out of date.", None)
        return self._as_json(text), [], False

    def _as_json(self, text: str) -> dict:
        """Parse research JSON; if the reply wasn't clean JSON, ask once (without searching again) to reformat it."""
        try:
            return _parse_json(text)
        except ValueError:
            reply = self.client.messages.create(
                model=self.model, max_tokens=8000, system=_prompt("company_research.txt"),
                messages=[{"role": "user", "content": "Reformat this research as the JSON object described, "
                           f"keeping every fact and URL. Return ONLY JSON.\n\n{text}"}])
            return _parse_json(_text_and_sources(reply)[0])

    # ------------------------------------------------------------ synthesis
    def synthesise(self, job_description: str, resume: str, research: dict, current_ctc: float,
                   currency: str) -> dict:
        user = (f"<current_annual_ctc currency=\"{currency}\">{current_ctc:.0f}</current_annual_ctc>\n"
                f"<company_research>\n{json.dumps(research, ensure_ascii=False)}\n</company_research>\n"
                f"<job_description>\n{job_description}\n</job_description>\n<resume>\n{resume}\n</resume>")
        reply = self.client.messages.create(model=self.model, max_tokens=10000,
                                            system=_prompt("interview_prep.txt"),
                                            messages=[{"role": "user", "content": user}])
        text, _ = _text_and_sources(reply)
        return _parse_json(text)

    def fill_questions(self, job_description: str, resume: str, existing: list[Question],
                       missing: dict[str, int]) -> list:
        need = ", ".join(f"{n} {level}" for level, n in missing.items())
        asked = "\n".join(f"- {q.question}" for q in existing)
        reply = self.client.messages.create(
            model=self.model, max_tokens=4000, system=_prompt("interview_prep.txt"),
            messages=[{"role": "user", "content":
                       f"Write ONLY these additional mock interview questions: {need}. Do not repeat:\n{asked}\n\n"
                       f"<job_description>\n{job_description}\n</job_description>\n<resume>\n{resume}\n</resume>\n"
                       'Return ONLY JSON: {"mock_interview": [{"difficulty": "...", "question": "...", '
                       '"why_asked": "...", "answer_tip": "..."}]}'}])
        text, _ = _text_and_sources(reply)
        return _parse_json(text).get("mock_interview", [])

    # ------------------------------------------------------------ pipeline
    def prepare(self, job_description: str, resume: str, current_ctc: float, currency: str = "INR",
                company: str = "", location: str = "") -> InterviewPrep:
        currency = (currency or "INR").upper()
        research, sources, searched = self.research(job_description, company, location, currency)
        plan = self.synthesise(job_description, resume, research, current_ctc, currency)

        questions, missing = normalise_questions(plan.get("mock_interview", []))
        warnings = []
        if missing:
            extra = self.fill_questions(job_description, resume, questions, missing)
            questions, missing = normalise_questions([q.__dict__ for q in questions] + list(extra))
            if missing:
                warnings.append("Mock interview is short of: " +
                                ", ".join(f"{n} {k}" for k, n in missing.items()) + ".")

        realistic, ambitious, salary_warnings = check_salaries(
            _salary(plan.get("realistic_expected_salary"), currency),
            _salary(plan.get("ambitious_expected_salary"), currency), current_ctc, currency)
        warnings = salary_warnings + warnings
        if not searched:
            warnings.insert(0, "Web search was unavailable, so company details come from the model's "
                               "general knowledge and may be out of date. Verify before relying on them.")

        for item in research.get("ratings", []) + research.get("salary_data", []):
            if isinstance(item, dict) and str(item.get("url", "")).startswith("http"):
                sources.append({"title": item.get("site") or item.get("source") or item["url"], "url": item["url"]})

        about = plan.get("prepare_about") or {}
        return InterviewPrep(
            company=str(research.get("company", company or "")).strip() or "the company",
            role=str(research.get("role", "")).strip(),
            company_culture=str(research.get("company_culture", "")).strip(),
            current_trends=[str(t) for t in research.get("current_trends", []) if str(t).strip()],
            ratings=[r for r in research.get("ratings", []) if isinstance(r, dict)],
            salary_data=[s for s in research.get("salary_data", []) if isinstance(s, dict)],
            market_band=research.get("market_band") or {},
            focus_areas=[str(f) for f in research.get("focus_areas", [])],
            current_ctc=current_ctc, currency=currency,
            realistic=realistic, ambitious=ambitious,
            prepare_about={k: [str(x) for x in about.get(k, [])]
                           for k in ("from_job_description", "industry", "company_focus")},
            mock_interview=questions, sources=_dedupe(sources), warnings=warnings, web_search_used=searched)


def prep_to_markdown(prep: InterviewPrep) -> str:
    lines = [f"# Interview prep: {prep.role or 'Role'} at {prep.company}", ""]
    if prep.warnings:
        lines += ["> **Notes:** " + " ".join(prep.warnings), ""]
    lines += ["## Company Culture:", "", prep.company_culture or "No reliable information found.", ""]
    if prep.ratings:
        lines += ["Ratings: " + "; ".join(f"{r.get('site', '?')} {r.get('rating', '?')}"
                                          f"{' (' + str(r['reviews']) + ' reviews)' if r.get('reviews') else ''}"
                                          for r in prep.ratings), ""]
    lines += ["## Current Trends:", ""] + [f"- {t}" for t in prep.current_trends or ["No recent trends found."]] + [""]
    lines += ["## Salary", "", f"Current CTC: {format_money(prep.current_ctc, prep.currency)}", ""]
    for label, fig in (("Realistic Expected Salary", prep.realistic), ("Ambitious Expected Salary", prep.ambitious)):
        if fig:
            lines += [f"**{label}: {format_money(fig.amount, fig.currency)}**  ", fig.rationale, ""]
        else:
            lines += [f"**{label}:** could not be derived.", ""]
    if prep.salary_data:
        lines += ["Salary data found:", ""] + [
            f"- {s.get('role', '')} ({s.get('location', '')}): {s.get('amount', '')} — {s.get('source', '')}"
            for s in prep.salary_data] + [""]
    lines += ["## Prepare About:", ""]
    for key, title in (("from_job_description", "From the job description"), ("industry", "Industry topics"),
                       ("company_focus", "Company focus areas")):
        items = prep.prepare_about.get(key) or []
        if items:
            lines += [f"**{title}**", ""] + [f"- {i}" for i in items] + [""]
    lines += ["## Mock Interview", ""]
    for level in ("hard", "medium", "easy"):
        qs = [q for q in prep.mock_interview if q.difficulty == level]
        if qs:
            lines += [f"### {level.title()} ({len(qs)})", ""]
            for i, q in enumerate(qs, 1):
                lines += [f"{i}. **{q.question}**", f"   - Why it's asked: {q.why_asked}",
                          f"   - Tip: {q.answer_tip}"]
            lines += [""]
    if prep.sources:
        lines += ["## Sources", ""] + [f"- [{s['title']}]({s['url']})" for s in prep.sources[:25]] + [""]
    lines += ["---", "_Company details and salary figures come from public sources and AI synthesis. "
              "Verify important facts before relying on them._", ""]
    return "\n".join(lines)
