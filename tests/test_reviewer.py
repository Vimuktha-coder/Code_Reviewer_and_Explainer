import json
from types import SimpleNamespace

import groq
import httpx
import pytest

from code_reviewer.reviewer import (
    AuthError,
    CodeReviewer,
    MalformedResponse,
    RateLimited,
    ServiceUnavailable,
    parse_json,
    strip_line_prefixes,
)

CODE = "def add(a, b):\n    return a + b"
GOOD = {
    "is_code": True,
    "language": "Python",
    "language_confidence": "high",
    "summary": "Adds two numbers.",
    "issues": [{"line": "1", "severity": "low", "category": "style", "title": "No types"}],
    "refactored_code": "def add(a: int, b: int) -> int:\n    return a + b",
    "complexity": {"time": "O(1)", "space": "O(1)", "notes": ""},
    "readability": {"score": 9, "notes": "Clear."},
}


def completion(payload, prompt=100, out=50):
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=out),
    )


class FakeClient:
    """Stands in for groq.Groq; returns or raises queued items in order."""

    def __init__(self, *queue):
        self.queue = list(queue)
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **_kwargs):
        self.calls += 1
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def status_error(cls, code):
    request = httpx.Request("POST", "https://api.groq.com/test")
    return cls("boom", response=httpx.Response(code, request=request), body=None)


def run(client, **kw):
    return CodeReviewer(client).review(CODE, "Quick scan", model="m", **kw)


def test_happy_path_returns_typed_review_with_metadata():
    review = run(FakeClient(completion(GOOD)), filename="add.py")
    assert review.result.language == "Python"
    assert review.result.issues[0].title == "No types"
    assert (review.meta.prompt_tokens, review.meta.completion_tokens) == (100, 50)
    assert review.meta.cached is False and review.filename == "add.py"


def test_identical_request_is_served_from_cache():
    client = FakeClient(completion(GOOD))
    reviewer = CodeReviewer(client)
    first = reviewer.review(CODE, "Quick scan", model="m")
    second = reviewer.review(CODE, "Quick scan", model="m")
    assert client.calls == 1
    assert second.meta.cached and not first.meta.cached


def test_different_depth_is_not_a_cache_hit():
    client = FakeClient(completion(GOOD), completion(GOOD))
    reviewer = CodeReviewer(client)
    reviewer.review(CODE, "Quick scan", model="m")
    reviewer.review(CODE, "Deep review", model="m")
    assert client.calls == 2


def test_retries_once_on_malformed_json_then_succeeds():
    client = FakeClient(completion("not json at all"), completion(GOOD))
    assert run(client).result.language == "Python"
    assert client.calls == 2


def test_raises_after_two_malformed_responses():
    client = FakeClient(completion("nope"), completion("still nope"))
    with pytest.raises(MalformedResponse):
        run(client)
    assert client.calls == 2


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (status_error(groq.AuthenticationError, 401), AuthError),
        (status_error(groq.RateLimitError, 429), RateLimited),
        (status_error(groq.InternalServerError, 500), ServiceUnavailable),
        (
            groq.APIConnectionError(request=httpx.Request("POST", "https://api.groq.com/x")),
            ServiceUnavailable,
        ),
    ],
)
def test_sdk_errors_become_user_safe_errors(exc, expected):
    with pytest.raises(expected):
        run(FakeClient(exc))


def test_not_code_result_passes_through():
    payload = {"is_code": False, "not_code_reason": "This is a recipe."}
    review = run(FakeClient(completion(payload)))
    assert review.result.is_code is False and "recipe" in review.result.not_code_reason


def test_echoed_line_numbers_are_stripped_from_refactor():
    payload = {**GOOD, "refactored_code": "   1: def add(a, b):\n   2:     return a + b"}
    review = run(FakeClient(completion(payload)))
    assert review.result.refactored_code == "def add(a, b):\n    return a + b"


def test_cache_evicts_oldest_entry():
    client = FakeClient(completion(GOOD), completion(GOOD), completion(GOOD))
    reviewer = CodeReviewer(client, cache_size=1)
    reviewer.review("a = 1 + 1 + 1", "Quick scan", model="m")
    reviewer.review("b = 2 + 2 + 2", "Quick scan", model="m")
    reviewer.review("a = 1 + 1 + 1", "Quick scan", model="m")  # evicted, so a third call
    assert client.calls == 3


def test_parse_json_tolerates_fences_and_chatter():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! Here you go:\n{"a": 1}\nHope that helps.') == {"a": 1}
    with pytest.raises(ValueError):
        parse_json("[1, 2, 3]")
    with pytest.raises(ValueError):
        parse_json("no braces here")


def test_strip_line_prefixes_leaves_normal_code_alone():
    code = "x = 1\ny = 2"
    assert strip_line_prefixes(code) == code
