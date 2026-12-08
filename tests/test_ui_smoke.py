"""End-to-end UI smoke tests using Streamlit's AppTest (no network, no API key)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    return AppTest.from_file(str(APP_PATH), default_timeout=30).run()


def test_app_renders(app):
    assert not app.exception
    assert "Code Reviewer" in app.title[0].value


def test_empty_input_shows_warning_not_crash(app):
    app.button[0].click().run()
    assert not app.exception
    assert any("Nothing to review" in w.value for w in app.warning)


def test_prose_input_is_rejected_locally(app):
    app.text_area[0].set_value("Can you please help me plan a birthday party for my friend?")
    app.button[0].click().run()
    assert any("plain text" in w.value for w in app.warning)


def test_missing_api_key_gives_clear_error(app):
    app.text_area[0].set_value("def add(a, b):\n    return a + b\n")
    app.button[0].click().run()
    assert any("API key" in e.value for e in app.error)


# --- full flow with a fake Groq client ------------------------------------------------ #
from code_reviewer import ui  # noqa: E402
from code_reviewer.reviewer import CodeReviewer  # noqa: E402
from tests.test_reviewer import GOOD, FakeClient, completion  # noqa: E402


def _app_with_fake_reviewer(monkeypatch, payload):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    reviewer = CodeReviewer(FakeClient(completion(payload)))
    monkeypatch.setattr(ui, "get_reviewer", lambda *_a, **_k: reviewer)
    at = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    at.text_area[0].set_value("def add(a, b):\n    return a + b\n")
    at.button[0].click().run()
    return at


def test_full_review_renders_results(monkeypatch):
    at = _app_with_fake_reviewer(monkeypatch, GOOD)
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Language"] == "Python"
    assert metrics["Issues found"] == "1"
    assert metrics["Time complexity"] == "O(1)"
    assert metrics["Readability"] == "9/10"
    assert len(at.expander) >= 2  # one issue + the diff view
    assert at.sidebar.selectbox  # history picker appeared


def test_model_says_not_code_shows_friendly_message(monkeypatch):
    payload = {"is_code": False, "not_code_reason": "This is a grocery list."}
    at = _app_with_fake_reviewer(monkeypatch, payload)
    assert not at.exception
    assert any("doesn't look like code" in w.value for w in at.warning)
    assert any("grocery list" in m.value for m in at.markdown)
