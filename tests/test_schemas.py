from code_reviewer.schemas import ReviewResult


def test_defaults_for_empty_object():
    r = ReviewResult.model_validate({})
    assert r.is_code and r.language == "Unknown" and r.issues == []
    assert r.readability.score == 5 and r.complexity.time == "n/a"


def test_unknown_enums_fall_back_instead_of_failing():
    r = ReviewResult.model_validate(
        {"issues": [{"title": "x", "severity": "SEVERE!!", "category": "vibes", "line": 7}]}
    )
    issue = r.issues[0]
    assert (issue.severity, issue.category, issue.line) == ("info", "maintainability", "7")


def test_readability_is_clamped_and_coerced():
    assert ReviewResult.model_validate({"readability": {"score": 99}}).readability.score == 10
    assert ReviewResult.model_validate({"readability": {"score": "7.4"}}).readability.score == 7
    assert ReviewResult.model_validate({"readability": {"score": "n/a"}}).readability.score == 5


def test_malformed_collections_are_tolerated():
    r = ReviewResult.model_validate(
        {"issues": ["junk", None, {"title": "ok"}], "refactor_notes": "single", "complexity": None}
    )
    assert len(r.issues) == 1 and r.refactor_notes == ["single"] and r.complexity.space == "n/a"


def test_is_code_accepts_string_booleans():
    assert ReviewResult.model_validate({"is_code": "false"}).is_code is False
    assert ReviewResult.model_validate({"is_code": "true"}).is_code is True


def test_issues_sorted_by_severity_and_counted():
    r = ReviewResult.model_validate(
        {
            "issues": [
                {"title": "a", "severity": "low"},
                {"title": "b", "severity": "critical"},
                {"title": "c", "severity": "low"},
            ]
        }
    )
    assert [i.title for i in r.sorted_issues()] == ["b", "a", "c"]
    assert r.severity_counts() == {"critical": 1, "low": 2}
