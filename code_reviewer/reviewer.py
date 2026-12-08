"""Service layer: talks to Groq, validates the response, and returns a typed Review.

The UI never touches the SDK directly. That keeps error handling in one place and makes
the whole flow testable with a fake client.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections import OrderedDict
from dataclasses import replace
from datetime import datetime
from typing import Any

import groq
from groq import Groq

from .prompts import MAX_OUTPUT_TOKENS, SYSTEM_PROMPT, build_user_message
from .schemas import Review, ReviewMeta, ReviewResult

logger = logging.getLogger(__name__)

PARSE_ATTEMPTS = 2


class ReviewError(Exception):
    """Base class. The message is always safe to display to end users."""


class AuthError(ReviewError):
    pass


class RateLimited(ReviewError):
    pass


class ServiceUnavailable(ReviewError):
    pass


class MalformedResponse(ReviewError):
    pass


def parse_json(raw: str) -> dict[str, Any]:
    """Parse model output, tolerating markdown fences or text around the JSON object."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("No JSON object found in model output.") from None
        data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("Model output was JSON but not an object.")
    return data


_LINE_PREFIX = re.compile(r"^\s*\d+: ?")


def strip_line_prefixes(code: str) -> str:
    """Models sometimes echo our 'N: ' line numbers into the refactor; remove them if so."""
    lines = code.splitlines()
    non_empty = [ln for ln in lines if ln.strip()]
    if non_empty and all(_LINE_PREFIX.match(ln) for ln in non_empty):
        return "\n".join(_LINE_PREFIX.sub("", ln, count=1) for ln in lines)
    return code


class CodeReviewer:
    def __init__(self, client: Any, *, cache_size: int = 32) -> None:
        self._client = client
        self._cache: OrderedDict[str, Review] = OrderedDict()
        self._cache_size = cache_size

    @classmethod
    def from_credentials(
        cls,
        api_key: str,
        *,
        timeout_s: float = 60.0,
        max_retries: int = 2,
        cache_size: int = 32,
    ) -> CodeReviewer:
        # The SDK already retries 429/5xx and connection errors with backoff.
        client = Groq(api_key=api_key, timeout=timeout_s, max_retries=max_retries)
        return cls(client, cache_size=cache_size)

    def review(
        self, code: str, depth: str, *, model: str, filename: str | None = None
    ) -> Review:
        key = hashlib.sha256(f"{model}\0{depth}\0{filename}\0{code}".encode()).hexdigest()
        if key in self._cache:
            self._cache.move_to_end(key)
            hit = self._cache[key]
            logger.info("cache hit model=%s depth=%s", model, depth)
            return replace(hit, created_at=datetime.now(), meta=replace(hit.meta, cached=True))

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_message(code, depth, filename)},
        ]
        started = time.perf_counter()
        last_error: Exception | None = None
        for attempt in range(1, PARSE_ATTEMPTS + 1):
            completion = self._call(model, messages, depth)
            content = completion.choices[0].message.content or ""
            try:
                result = ReviewResult.model_validate(parse_json(content))
                break
            except ValueError as exc:  # JSONDecodeError and pydantic.ValidationError
                last_error = exc
                logger.warning("unparseable model output (attempt %d): %s", attempt, exc)
        else:
            raise MalformedResponse(
                "The model returned a response I couldn't read. Please try again."
            ) from last_error

        if result.is_code:
            result = result.model_copy(
                update={"refactored_code": strip_line_prefixes(result.refactored_code)}
            )

        usage = getattr(completion, "usage", None)
        meta = ReviewMeta(
            model=model,
            depth=depth,
            latency_s=time.perf_counter() - started,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )
        review = Review(original=code, result=result, meta=meta, filename=filename)

        self._cache[key] = review
        while len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        logger.info(
            "review ok model=%s depth=%s latency=%.2fs tokens=%d+%d",
            model, depth, meta.latency_s, meta.prompt_tokens, meta.completion_tokens,
        )
        return review

    def _call(self, model: str, messages: list[dict[str, str]], depth: str) -> Any:
        try:
            return self._client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.2,
                max_tokens=MAX_OUTPUT_TOKENS[depth],
                response_format={"type": "json_object"},
            )
        except groq.AuthenticationError as exc:
            raise AuthError("Groq rejected the API key. Check GROQ_API_KEY.") from exc
        except groq.RateLimitError as exc:
            raise RateLimited(
                "Groq rate limit reached. Wait a moment, or switch to the faster 8B model."
            ) from exc
        except groq.APIConnectionError as exc:  # includes timeouts
            raise ServiceUnavailable(
                "Couldn't reach Groq. Check your connection and try again."
            ) from exc
        except groq.APIStatusError as exc:
            logger.error("groq api error status=%s", exc.status_code)
            raise ServiceUnavailable(
                f"Groq returned an error (HTTP {exc.status_code}). Please try again."
            ) from exc
