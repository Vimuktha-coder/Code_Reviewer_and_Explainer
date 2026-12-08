"""Export a Review as Markdown (human-readable) or JSON (machine-readable)."""

from __future__ import annotations

import dataclasses
import json
import re

from .languages import highlight_tag
from .schemas import Review

SEVERITY_ICON = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵", "info": "⚪"}


def fence(code: str, lang: str = "") -> str:
    """Markdown code fence that can't be broken by backticks inside the code."""
    longest = max((len(m) for m in re.findall(r"`+", code)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}{lang}\n{code}\n{ticks}"


def build_markdown(review: Review) -> str:
    r, meta = review.result, review.meta
    tag = highlight_tag(r.language)
    issues = r.sorted_issues()

    out = [
        f"# Code Review: {r.language}",
        "",
        f"*Generated {review.created_at:%Y-%m-%d %H:%M} · {meta.depth} · model `{meta.model}`*",
        "",
        "## Summary",
        r.summary.strip(),
        "",
        f"## Issues ({len(issues)})",
    ]
    if not issues:
        out.append("No significant issues found.")
    for n, issue in enumerate(issues, 1):
        icon = SEVERITY_ICON.get(issue.severity, "")
        out += [
            "",
            f"### {n}. {icon} [{issue.severity.upper()}] {issue.title}",
            f"- **Line(s):** {issue.line}",
            f"- **Category:** {issue.category}",
            f"- **Problem:** {issue.explanation}",
            f"- **Fix:** {issue.fix}",
        ]
    out += [
        "",
        "## Complexity & Readability",
        f"- **Time:** {r.complexity.time}",
        f"- **Space:** {r.complexity.space}",
        f"- **Notes:** {r.complexity.notes}",
        f"- **Readability:** {r.readability.score}/10. {r.readability.notes}",
        "",
        "## Original Code",
        fence(review.original, tag),
        "",
        "## Refactored Code",
        fence(r.refactored_code, tag),
    ]
    if r.refactor_notes:
        out += ["", "### What changed"] + [f"- {note}" for note in r.refactor_notes]
    return "\n".join(out) + "\n"


def build_json(review: Review) -> str:
    payload = {
        "meta": dataclasses.asdict(review.meta),
        "filename": review.filename,
        "created_at": review.created_at.isoformat(),
        "original": review.original,
        "review": review.result.model_dump(),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)
