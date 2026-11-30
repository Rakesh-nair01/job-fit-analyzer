"""Claude-powered requirement extraction and fit assessment."""

from __future__ import annotations

import json
import os
import re
from importlib import resources

from .models import Assessment, Priority, Requirement, Status

DEFAULT_MODEL = os.environ.get("JOBFIT_MODEL", "claude-sonnet-5-5")


def _prompt(name: str) -> str:
    return resources.files("job_fit.prompts").joinpath(name).read_text(encoding="utf-8")


def _parse_json(text: str) -> dict:
    """Parse a JSON object from a model reply, tolerating code fences or stray prose."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1:
            text = text[start:end + 1]
    return json.loads(text)


class ClaudeAnalyzer:
    def __init__(self, model: str = DEFAULT_MODEL, client=None):
        if client is None:
            import anthropic  # imported lazily so offline mode needs no SDK
            client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
        self.client = client
        self.model = model

    def _ask(self, system: str, user: str, max_tokens: int = 4000) -> dict:
        reply = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=0,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(block.text for block in reply.content if getattr(block, "type", "") == "text")
        return _parse_json(text)

    def extract_requirements(self, job_description: str) -> tuple[str, list[Requirement]]:
        data = self._ask(_prompt("extract_requirements.txt"),
                         f"<job_description>\n{job_description}\n</job_description>")
        reqs = []
        for i, item in enumerate(data.get("requirements", []), start=1):
            priority = Priority.PREFERRED if str(item.get("priority", "")).lower().startswith("pref") else Priority.MUST
            reqs.append(Requirement(id=str(item.get("id") or f"R{i}"), text=item["text"].strip(),
                                    priority=priority, category=item.get("category", "general")))
        return data.get("job_title", "Untitled role"), reqs

    def assess(self, requirements: list[Requirement], resume: str) -> list[Assessment]:
        listing = "\n".join(f"{r.id} [{r.priority.value}] {r.text}" for r in requirements)
        data = self._ask(_prompt("assess_fit.txt"),
                         f"<requirements>\n{listing}\n</requirements>\n\n<resume>\n{resume}\n</resume>",
                         max_tokens=8000)
        by_id = {str(a.get("id")): a for a in data.get("assessments", [])}
        out = []
        for r in requirements:
            a = by_id.get(r.id, {})
            try:
                status = Status(str(a.get("status", "gap")).lower())
            except ValueError:
                status = Status.GAP
            out.append(Assessment(requirement=r, status=status,
                                  evidence=[q for q in a.get("evidence", []) if isinstance(q, str)],
                                  rationale=a.get("rationale", ""), suggestion=a.get("suggestion", "")))
        return out
