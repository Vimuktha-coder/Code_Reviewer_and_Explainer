import pytest

from code_reviewer.validation import InputError, looks_like_prose, validate_input

LIMITS = {"min_chars": 10, "max_chars": 200}


def test_rejects_empty_and_whitespace():
    for text in ("", "   \n\n  "):
        with pytest.raises(InputError):
            validate_input(text, **LIMITS)


def test_rejects_too_short():
    with pytest.raises(InputError, match="too short"):
        validate_input("x = 1", **LIMITS)


def test_rejects_too_long():
    with pytest.raises(InputError, match="limit"):
        validate_input("a = 1\n" * 100, **LIMITS)


def test_rejects_binary():
    with pytest.raises(InputError, match="binary"):
        validate_input("abc\x00def ghijklmnop", **LIMITS)


def test_normalises_newlines_and_keeps_indentation():
    out = validate_input("\n\n    def f():\r\n        return 1\r\n\n", **LIMITS)
    assert out == "    def f():\n        return 1"


@pytest.mark.parametrize(
    "text",
    [
        "Can you please help me write a poem about the sea and the sky?",
        "I went to the store yesterday.\nThen I came home and made dinner for everyone.",
    ],
)
def test_detects_obvious_prose(text):
    assert looks_like_prose(text)


@pytest.mark.parametrize(
    "text",
    [
        "def add(a, b):\n    return a + b\n",
        "SELECT * FROM users WHERE id = 1;",
        "SELECT name, email FROM users WHERE active ORDER BY name",
        "# TODO: fix this later when we have more time for it.",
        "const x = items.map((i) => i * 2);",
        "",
    ],
)
def test_does_not_flag_code_as_prose(text):
    assert not looks_like_prose(text)
