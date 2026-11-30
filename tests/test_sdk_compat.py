"""Guard against SDK drift: only pass arguments the installed Anthropic SDK accepts."""

import inspect
import json
from types import SimpleNamespace

import pytest

anthropic = pytest.importorskip("anthropic")
from anthropic.resources.messages import Messages  # noqa: E402

from job_fit.llm import ClaudeAnalyzer  # noqa: E402

ACCEPTED = set(inspect.signature(Messages.create).parameters) - {"self"}


class StrictClient:
    def __init__(self):
        self.messages = self

    def create(self, **kwargs):
        unknown = set(kwargs) - ACCEPTED
        assert not unknown, f"Messages.create() does not accept: {sorted(unknown)}"
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(
            {"job_title": "PM", "requirements": [{"id": "R1", "text": "SQL", "priority": "must"}]}))])


def test_only_supported_arguments_are_sent():
    title, reqs = ClaudeAnalyzer(client=StrictClient()).extract_requirements("Requirements:\n- SQL")
    assert title == "PM" and reqs[0].text == "SQL"
