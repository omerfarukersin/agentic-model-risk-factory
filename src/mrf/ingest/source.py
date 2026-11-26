"""Reading legacy source files with line numbers, so every quoted passage has an exact locator."""

from __future__ import annotations

from pathlib import Path


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def numbered(lines: list[str], start: int = 1) -> str:
    width = len(str(start + len(lines)))
    return "\n".join(f"{i:>{width}}| {line}" for i, line in enumerate(lines, start=start))


def snippet(path: Path, start_line: int, end_line: int, context: int = 0) -> tuple[str, int, int]:
    """Lines [start_line, end_line] (1-based, inclusive) plus context, numbered. Returns (text, first, last)."""
    lines = read_lines(path)
    first = max(1, start_line - context)
    last = min(len(lines), end_line + context)
    return numbered(lines[first - 1 : last], start=first), first, last


def locator(rel_path: str, start_line: int, end_line: int | None = None) -> str:
    if end_line is None or end_line == start_line:
        return f"{rel_path}#L{start_line}"
    return f"{rel_path}#L{start_line}-L{end_line}"
