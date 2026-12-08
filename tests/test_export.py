import json

from code_reviewer.export import build_json, build_markdown, fence
from code_reviewer.schemas import Review, ReviewMeta, ReviewResult


def make_review(refactored="print('hi')"):
    result = ReviewResult.model_validate(
        {
            "language": "Python",
            "summary": "Prints hi.",
            "issues": [
                {"line": "1", "severity": "high", "category": "security", "title": "Bad thing"},
                {"line": "2", "severity": "low", "category": "style", "title": "Nit"},
            ],
            "refactored_code": refactored,
            "refactor_notes": ["Renamed things"],
            "readability": {"score": 8, "notes": "Fine"},
        }
    )
    return Review(
        original="print('hello')", result=result, meta=ReviewMeta(model="m", depth="Quick scan")
    )


def test_markdown_has_all_sections_in_severity_order():
    md = build_markdown(make_review())
    for heading in ("# Code Review: Python", "## Summary", "## Issues (2)", "## Original Code",
                    "## Refactored Code", "### What changed"):
        assert heading in md
    assert md.index("Bad thing") < md.index("Nit")
    assert "8/10" in md


def test_fence_survives_backticks_in_code():
    code = "print('''```inside```''')"
    block = fence(code, "python")
    assert block.startswith("````python") and block.endswith("````")


def test_json_export_round_trips():
    data = json.loads(build_json(make_review()))
    assert data["review"]["language"] == "Python"
    assert data["meta"]["model"] == "m"
    assert data["original"] == "print('hello')"
