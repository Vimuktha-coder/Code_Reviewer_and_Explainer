"""Typed, validated models for the review the LLM returns.

LLMs are unreliable JSON producers, so every field is coerced defensively: unknown enum
values fall back to safe defaults, scores are clamped, and malformed list items are dropped.
A single odd field should never crash the app or discard an otherwise good review.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, get_args

from pydantic import BaseModel, Field, field_validator

Severity = Literal["critical", "high", "medium", "low", "info"]
Category = Literal["bug", "security", "performance", "style", "maintainability"]
Confidence = Literal["high", "medium", "low"]
Depth = Literal["Quick scan", "Deep review"]

DEPTHS: tuple[str, ...] = get_args(Depth)
SEVERITY_ORDER: dict[str, int] = {s: i for i, s in enumerate(get_args(Severity))}


def _choice(value: Any, allowed: tuple[str, ...], default: str) -> str:
    text = str(value or "").strip().lower()
    return text if text in allowed else default


def _text_or(value: Any, default: str) -> str:
    text = str(value).strip() if value is not None else ""
    return text or default


class Issue(BaseModel):
    line: str = "general"
    severity: Severity = "info"
    category: Category = "maintainability"
    title: str = "Untitled issue"
    explanation: str = ""
    fix: str = ""

    @field_validator("line", mode="before")
    @classmethod
    def _line(cls, v: Any) -> str:
        return _text_or(v, "general")

    @field_validator("severity", mode="before")
    @classmethod
    def _severity(cls, v: Any) -> str:
        return _choice(v, get_args(Severity), "info")

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v: Any) -> str:
        return _choice(v, get_args(Category), "maintainability")

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, v: Any) -> str:
        return _text_or(v, "Untitled issue")

    @field_validator("explanation", "fix", mode="before")
    @classmethod
    def _strings(cls, v: Any) -> str:
        return "" if v is None else str(v)


class Complexity(BaseModel):
    time: str = "n/a"
    space: str = "n/a"
    notes: str = ""

    @field_validator("time", "space", mode="before")
    @classmethod
    def _na(cls, v: Any) -> str:
        return _text_or(v, "n/a")

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, v: Any) -> str:
        return "" if v is None else str(v)


class Readability(BaseModel):
    score: int = Field(default=5, ge=1, le=10)
    notes: str = ""

    @field_validator("score", mode="before")
    @classmethod
    def _score(cls, v: Any) -> int:
        try:
            return max(1, min(10, round(float(v))))
        except (TypeError, ValueError):
            return 5

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, v: Any) -> str:
        return "" if v is None else str(v)


class ReviewResult(BaseModel):
    is_code: bool = True
    not_code_reason: str = ""
    language: str = "Unknown"
    language_confidence: Confidence = "medium"
    summary: str = ""
    issues: list[Issue] = Field(default_factory=list)
    refactored_code: str = ""
    refactor_notes: list[str] = Field(default_factory=list)
    complexity: Complexity = Field(default_factory=Complexity)
    readability: Readability = Field(default_factory=Readability)

    @field_validator("is_code", mode="before")
    @classmethod
    def _is_code(cls, v: Any) -> bool:
        if isinstance(v, str):
            return v.strip().lower() not in {"false", "no", "0", ""}
        return bool(v)

    @field_validator("language", mode="before")
    @classmethod
    def _language(cls, v: Any) -> str:
        return _text_or(v, "Unknown")

    @field_validator("language_confidence", mode="before")
    @classmethod
    def _confidence(cls, v: Any) -> str:
        return _choice(v, get_args(Confidence), "medium")

    @field_validator("issues", mode="before")
    @classmethod
    def _issues(cls, v: Any) -> list[Any]:
        return [i for i in v if isinstance(i, dict)] if isinstance(v, list) else []

    @field_validator("refactor_notes", mode="before")
    @classmethod
    def _notes(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return [v] if v.strip() else []
        return [str(n) for n in v] if isinstance(v, list) else []

    @field_validator("complexity", "readability", mode="before")
    @classmethod
    def _objects(cls, v: Any) -> Any:
        return v if isinstance(v, dict) else {}

    @field_validator("summary", "refactored_code", "not_code_reason", mode="before")
    @classmethod
    def _strings(cls, v: Any) -> str:
        return "" if v is None else str(v)

    def sorted_issues(self) -> list[Issue]:
        return sorted(self.issues, key=lambda i: SEVERITY_ORDER.get(i.severity, 99))

    def severity_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for issue in self.issues:
            counts[issue.severity] = counts.get(issue.severity, 0) + 1
        return {s: counts[s] for s in SEVERITY_ORDER if s in counts}


@dataclass(frozen=True)
class ReviewMeta:
    model: str
    depth: str
    latency_s: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached: bool = False


@dataclass(frozen=True)
class Review:
    """A completed review plus everything needed to display or export it."""

    original: str
    result: ReviewResult
    meta: ReviewMeta
    filename: str | None = None
    created_at: datetime = field(default_factory=datetime.now)

    @property
    def label(self) -> str:
        what = self.result.language if self.result.is_code else "not code"
        return f"{self.created_at:%H:%M:%S} · {what} · {self.meta.depth}"
