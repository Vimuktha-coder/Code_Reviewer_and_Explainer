"""Tiny eval harness: does the reviewer catch bugs we planted on purpose?

Each sample has known issues. An expectation is "hit" if any reported issue's
title/explanation/fix mentions one of its keywords. Reports recall per case.

    python -m evals.run_evals                      # Deep review, default model
    python -m evals.run_evals --depth "Quick scan" --model llama-3.1-8b-instant
"""

from __future__ import annotations

import argparse
import sys

from code_reviewer.config import AVAILABLE_MODELS, get_settings
from code_reviewer.reviewer import CodeReviewer, ReviewError
from code_reviewer.samples import SAMPLES
from code_reviewer.schemas import DEPTHS

CASES = [
    {
        "sample": "Python · SQL injection, O(n²), edge cases",
        "expect": {
            "SQL injection": ["injection", "parameteriz", "placeholder"],
            "Division by zero on empty list": ["zero", "empty"],
            "Quadratic duplicate search": ["o(n^2)", "o(n²)", "quadratic", "nested"],
            "Connection never closed": ["close", "resource", "context manager", "leak"],
        },
    },
    {
        "sample": "JavaScript · async bug, XSS",
        "expect": {
            "forEach(async) is not awaited": ["foreach", "await", "promise.all", "async"],
            "XSS via innerHTML": ["xss", "innerhtml", "sanitiz", "escape", "textcontent"],
            "No error handling on fetch": ["error handling", "try", "catch", "res.ok", "status"],
        },
    },
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--depth", choices=DEPTHS, default="Deep review")
    parser.add_argument("--model", default=get_settings().model, help=", ".join(AVAILABLE_MODELS))
    args = parser.parse_args()

    settings = get_settings()
    if not settings.api_key:
        print("GROQ_API_KEY is not set.", file=sys.stderr)
        return 2
    reviewer = CodeReviewer.from_credentials(settings.api_key)

    hits = total = 0
    print(f"model={args.model} depth={args.depth}\n")
    for case in CASES:
        filename, code = SAMPLES[case["sample"]]
        try:
            review = reviewer.review(code, args.depth, model=args.model, filename=filename)
        except ReviewError as exc:
            print(f"{case['sample']}: ERROR {exc}")
            total += len(case["expect"])
            continue
        corpus = " ".join(
            f"{i.title} {i.explanation} {i.fix}" for i in review.result.issues
        ).lower()
        n_issues = len(review.result.issues)
        print(f"{case['sample']}  ({review.meta.latency_s:.1f}s, {n_issues} issues)")
        for name, keywords in case["expect"].items():
            ok = any(k in corpus for k in keywords)
            hits += ok
            total += 1
            print(f"  [{'PASS' if ok else 'MISS'}] {name}")
        print()

    recall = hits / total if total else 0.0
    print(f"Recall: {hits}/{total} = {recall:.0%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
