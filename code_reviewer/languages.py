"""Language hints from file names, and mapping to syntax-highlighter tags."""

from __future__ import annotations

import os

EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript (JSX)",
    ".ts": "TypeScript",
    ".tsx": "TypeScript (TSX)",
    ".java": "Java",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".hpp": "C++",
    ".cs": "C#",
    ".go": "Go",
    ".rs": "Rust",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".kt": "Kotlin",
    ".scala": "Scala",
    ".sql": "SQL",
    ".sh": "Shell",
    ".bash": "Shell",
    ".ps1": "PowerShell",
    ".html": "HTML",
    ".css": "CSS",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".lua": "Lua",
    ".r": "R",
    ".dart": "Dart",
}

_HIGHLIGHT_ALIASES = {
    "c++": "cpp",
    "c#": "csharp",
    "shell": "bash",
    "objective-c": "objectivec",
}


def language_hint(filename: str | None) -> str | None:
    """Best-guess language from a file extension, or None."""
    if not filename:
        return None
    return EXTENSION_LANGUAGES.get(os.path.splitext(filename)[1].lower())


def highlight_tag(language: str) -> str:
    """Convert a human language name ('C++', 'JavaScript (JSX)') to a highlighter tag."""
    base = language.split("(")[0].strip().lower()
    if "(" in language:
        suffix = language.split("(")[1].rstrip(")").strip().lower()
        if suffix in {"jsx", "tsx"}:
            return suffix
    return _HIGHLIGHT_ALIASES.get(base, base.replace(" ", ""))
