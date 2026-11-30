"""Data structures shared across the analyzer."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Priority(str, Enum):
    MUST = "must"          # explicitly required / mandatory
    PREFERRED = "preferred"  # nice-to-have, plus, preferred


class Status(str, Enum):
    MET = "met"
    PARTIAL = "partial"
    GAP = "gap"


@dataclass
class Requirement:
    id: str
    text: str
    priority: Priority = Priority.MUST
    category: str = "general"


@dataclass
class Assessment:
    requirement: Requirement
    status: Status
    evidence: list[str] = field(default_factory=list)  # verbatim quotes from the resume
    rationale: str = ""
    suggestion: str = ""   # honest resume edit or a learning action
    verified: bool = True  # False if a quoted piece of evidence was not found in the resume


@dataclass
class FitReport:
    job_title: str
    assessments: list[Assessment]
    score: float           # 0-100
    knockouts: list[str]   # must-have requirements with no evidence
    mode: str              # "llm" or "offline"
    model: str = ""
