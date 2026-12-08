"""Streamlit UI. All business logic lives elsewhere; this module only renders and wires events."""

from __future__ import annotations

import difflib
import logging

import streamlit as st

from .config import AVAILABLE_MODELS, Settings, get_settings
from .export import SEVERITY_ICON, build_json, build_markdown
from .languages import EXTENSION_LANGUAGES, highlight_tag
from .reviewer import CodeReviewer, ReviewError
from .samples import SAMPLES
from .schemas import DEPTHS, Review
from .validation import InputError, looks_like_prose, validate_input

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

HISTORY_LIMIT = 10
NO_SAMPLE = "None"


@st.cache_resource(show_spinner=False)
def get_reviewer(api_key: str, timeout_s: float, max_retries: int) -> CodeReviewer:
    return CodeReviewer.from_credentials(api_key, timeout_s=timeout_s, max_retries=max_retries)


# --------------------------------------------------------------------------- #
# Input side
# --------------------------------------------------------------------------- #
def render_settings(settings: Settings) -> tuple[str, str]:
    with st.sidebar:
        st.header("Settings")
        depth = st.radio(
            "Review depth",
            DEPTHS,
            help="Quick: top issues, fast. Deep: full walkthrough, edge cases, bigger refactor.",
        )
        default = settings.model if settings.model in AVAILABLE_MODELS else AVAILABLE_MODELS[0]
        model = st.selectbox(
            "Model",
            AVAILABLE_MODELS,
            index=AVAILABLE_MODELS.index(default),
            help="70B is more accurate. 8B is faster and has higher rate limits.",
        )
        if settings.api_key:
            st.success("GROQ_API_KEY loaded")
        else:
            st.error("GROQ_API_KEY not found. Add it to a .env file.")
        st.caption(f"Input limit: {settings.max_chars:,} characters.")
    return depth, model


def _load_upload(uploaded) -> None:
    marker = (uploaded.name, uploaded.size)
    if st.session_state.get("_loaded_upload") == marker:
        return
    data = uploaded.getvalue()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("utf-8", errors="replace")
    st.session_state.code_input = text
    st.session_state.filename = uploaded.name
    st.session_state._loaded_upload = marker


def _load_sample(choice: str) -> None:
    if st.session_state.get("_loaded_sample") == choice:
        return
    st.session_state._loaded_sample = choice
    if choice != NO_SAMPLE:
        filename, code = SAMPLES[choice]
        st.session_state.code_input = code
        st.session_state.filename = filename


def render_input() -> tuple[str, str | None]:
    st.session_state.setdefault("code_input", "")
    st.session_state.setdefault("filename", None)

    up_col, sample_col = st.columns([3, 2])
    with up_col:
        uploaded = st.file_uploader(
            "Upload a source file (optional)",
            type=sorted(ext.lstrip(".") for ext in EXTENSION_LANGUAGES) + ["txt"],
        )
    with sample_col:
        choice = st.selectbox("Or try a sample", [NO_SAMPLE, *SAMPLES])

    if uploaded is not None:
        _load_upload(uploaded)
    _load_sample(choice)

    code = st.text_area(
        "Paste your code",
        key="code_input",
        height=300,
        placeholder="Paste code in any language here...",
    )
    return code, st.session_state.filename


def submit_review(
    raw_code: str, filename: str | None, depth: str, model: str, settings: Settings
) -> None:
    """Validate input, run the review, and store the result in session history."""
    try:
        code = validate_input(raw_code, min_chars=settings.min_chars, max_chars=settings.max_chars)
    except InputError as exc:
        st.warning(str(exc))
        return
    if looks_like_prose(code):
        st.warning(
            "This looks like plain text rather than code. "
            "Paste a source file or snippet and try again."
        )
        return
    if not settings.api_key:
        st.error("No API key found. Create a `.env` file with `GROQ_API_KEY=...` and restart.")
        return

    reviewer = get_reviewer(settings.api_key, settings.timeout_s, settings.max_retries)
    try:
        with st.spinner(f"Running {depth.lower()}..."):
            review = reviewer.review(code, depth, model=model, filename=filename)
    except ReviewError as exc:
        st.error(str(exc))
        return

    history: list[Review] = st.session_state.setdefault("history", [])
    history.append(review)
    del history[:-HISTORY_LIMIT]
    st.session_state.active = len(history) - 1


def render_history() -> Review | None:
    """Sidebar history picker. Returns the review to display, if any."""
    history: list[Review] = st.session_state.get("history", [])
    if not history:
        return None
    order = list(range(len(history) - 1, -1, -1))  # newest first
    active = min(st.session_state.get("active", len(history) - 1), len(history) - 1)
    with st.sidebar:
        st.divider()
        st.subheader("History")
        chosen = st.selectbox(
            "Past reviews",
            order,
            index=order.index(active),
            format_func=lambda i: history[i].label,
        )
    st.session_state.active = chosen
    return history[chosen]


# --------------------------------------------------------------------------- #
# Output side
# --------------------------------------------------------------------------- #
def render_review(review: Review) -> None:
    result, meta = review.result, review.meta

    if not result.is_code:
        st.warning("🤔 This doesn't look like code.")
        st.write(result.not_code_reason or "The input appears to be plain text.")
        st.caption("Paste a source file, function, or snippet and try again.")
        return

    issues = result.sorted_issues()
    tag = highlight_tag(result.language)

    st.divider()
    cost = f"{meta.prompt_tokens:,} in / {meta.completion_tokens:,} out tokens"
    st.caption(
        f"{meta.model} · {meta.depth} · {meta.latency_s:.1f}s · {cost}"
        + (" · served from cache" if meta.cached else "")
    )

    m1, m2, m3, m4 = st.columns(4)
    confidence = f"Detection confidence: {result.language_confidence}"
    m1.metric("Language", result.language, help=confidence)
    m2.metric("Issues found", len(issues))
    m3.metric("Time complexity", result.complexity.time)
    m4.metric("Readability", f"{result.readability.score}/10")

    st.markdown("#### 📖 What this code does")
    st.write(result.summary)

    st.markdown(f"#### 🐛 Bugs & vulnerabilities ({len(issues)})")
    if not issues:
        st.success("No significant issues found.")
    else:
        counts = result.severity_counts()
        st.caption(" · ".join(f"{SEVERITY_ICON[s]} {n} {s}" for s, n in counts.items()))
        categories = sorted({i.category for i in issues})
        picked = st.multiselect(
            "Filter by category",
            categories,
            default=categories,
            key=f"filter_{review.created_at.timestamp()}",
        )
        for issue in (i for i in issues if i.category in picked):
            label = (
                f"{SEVERITY_ICON[issue.severity]} {issue.severity.upper()} · "
                f"line {issue.line} · {issue.title}"
            )
            with st.expander(label, expanded=issue.severity in ("critical", "high")):
                st.caption(f"Category: {issue.category}")
                st.write(issue.explanation)
                st.markdown(f"**Fix:** {issue.fix}")

    st.markdown("#### 🔀 Original vs refactored")
    left, right = st.columns(2)
    with left:
        st.markdown("**Original**")
        st.code(review.original, language=tag, line_numbers=True)
    with right:
        st.markdown("**Refactored**")
        st.code(result.refactored_code, language=tag, line_numbers=True)

    if result.refactor_notes:
        st.markdown("**What changed and why**")
        for note in result.refactor_notes:
            st.markdown(f"- {note}")

    with st.expander("Show unified diff"):
        diff = "\n".join(
            difflib.unified_diff(
                review.original.splitlines(),
                result.refactored_code.splitlines(),
                fromfile="original",
                tofile="refactored",
                lineterm="",
            )
        )
        st.code(diff or "No differences.", language="diff")

    st.markdown("#### 📊 Complexity & readability")
    a, b = st.columns(2)
    with a:
        st.markdown(
            f"**Time:** `{result.complexity.time}`  \n**Space:** `{result.complexity.space}`"
        )
        st.write(result.complexity.notes)
    with b:
        st.progress(result.readability.score / 10)
        st.write(result.readability.notes)

    st.divider()
    stamp = f"{review.created_at:%Y%m%d-%H%M%S}"
    d1, d2 = st.columns(2)
    d1.download_button(
        "⬇️ Download review (.md)",
        data=build_markdown(review),
        file_name=f"code-review-{stamp}.md",
        mime="text/markdown",
        use_container_width=True,
    )
    d2.download_button(
        "⬇️ Download data (.json)",
        data=build_json(review),
        file_name=f"code-review-{stamp}.json",
        mime="application/json",
        use_container_width=True,
    )


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def main() -> None:
    st.set_page_config(page_title="Code Reviewer & Explainer", page_icon="🔍", layout="wide")
    st.title("🔍 Code Reviewer & Explainer")
    st.caption("Paste code, get a senior developer review without the ego.")

    settings = get_settings()
    depth, model = render_settings(settings)
    code, filename = render_input()

    if st.button("Review code", type="primary", use_container_width=True):
        submit_review(code, filename, depth, model, settings)

    review = render_history()
    if review is not None:
        render_review(review)
