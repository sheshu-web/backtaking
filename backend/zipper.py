from __future__ import annotations

import io
import re
import zipfile
from typing import Iterable

INVALID_SEGMENT_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def slugify_name(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return slug[:64] or "deconstruct-blueprint"


def _strip_comment(label: str) -> str:
    # Remove inline annotations like "main.py  # FastAPI entrypoint"
    return re.split(r"\s+(?:#|//|—|--)\s*", label, maxsplit=1)[0].strip()


def _sanitize_segment(segment: str) -> str:
    cleaned = INVALID_SEGMENT_CHARS_RE.sub("", segment).strip().rstrip(".")
    if cleaned in ("", ".", ".."):
        return ""
    return cleaned


def _is_likely_file(raw_label: str, explicit_dir: bool) -> bool:
    if explicit_dir:
        return False
    lower = raw_label.lower()
    known_no_ext = {
        "dockerfile",
        "makefile",
        "procfile",
        "license",
        "readme",
        ".gitignore",
        ".env",
        ".env.example",
        ".dockerignore",
        ".editorconfig",
    }
    if lower in known_no_ext or lower.startswith("."):
        # Hidden directories like .github/ have trailing slash -> caught by explicit_dir
        return True
    # Has an extension like .py, .ts, .json, .md, .yml, .toml
    if re.search(r"\.[a-zA-Z0-9]{1,10}$", raw_label):
        return True
    return False


def parse_folder_tree(folder_structure: str) -> list[str]:
    """
    Parse an ASCII directory tree into sorted unique relative POSIX directory paths.
    Only folders are returned (e.g. ["backend", "backend/app", "frontend/src"]).
    """
    raw_lines = [line.rstrip() for line in folder_structure.splitlines() if line.strip()]
    if not raw_lines:
        return []

    parsed_entries: list[tuple[int, str, bool]] = []
    for line in raw_lines:
        # Skip markdown code fences if present
        if line.strip().startswith("```"):
            continue

        # Measure prefix up to the first tree item name character
        m = re.match(r"^([\s│|]*)(?:(?:├──|└──|\|--|`--|\+--)\s*)?(.*)$", line)
        if not m:
            continue

        indent_raw, remainder = m.group(1), m.group(2).strip()
        if not remainder:
            continue

        cleaned_label = _strip_comment(remainder)
        if not cleaned_label:
            continue

        # Compute monotonic nesting level from visual column before the name
        has_branch = bool(re.search(r"(?:├──|└──|\|--|`--|\+--)", line))
        indent_len = len(indent_raw.replace("\t", "    "))
        if not has_branch and not parsed_entries:
            depth = -1  # root header line
        else:
            # Column position handles 2-, 3-, or 4-space indented trees cleanly
            depth = indent_len + (1 if has_branch else 0)

        explicit_dir = cleaned_label.endswith("/") or cleaned_label.endswith("\\")
        name_only = cleaned_label.rstrip("/\\")

        # Reject path traversal segments rather than flattening slashes into dots
        raw_parts = [p for p in re.split(r"[/\\]+", name_only) if p]
        if not raw_parts or any(p in (".", "..") for p in raw_parts):
            continue
        safe_parts = [_sanitize_segment(p) for p in raw_parts]
        if any(not p for p in safe_parts):
            continue
        safe_name = "/".join(safe_parts)

        is_file = _is_likely_file(raw_parts[-1], explicit_dir)
        parsed_entries.append((depth, safe_name, is_file))

    if not parsed_entries:
        return []

    # Drop the single top-level root folder wrapper if present so zip uses slug/ cleanly
    start_idx = 0
    if len(parsed_entries) > 1 and parsed_entries[0][0] == -1 and not parsed_entries[0][2]:
        start_idx = 1

    # Stack of (depth, segment_name)
    stack: list[tuple[int, str]] = []
    directories: set[str] = set()

    for depth, name, is_file in parsed_entries[start_idx:]:
        if depth == -1:
            depth = 0
        while stack and stack[-1][0] >= depth:
            stack.pop()

        if is_file:
            # Ensure parent directory path is captured even if omitted
            if stack:
                directories.add("/".join(seg for _, seg in stack))
            continue

        stack.append((depth, name))
        directories.add("/".join(seg for _, seg in stack))

    return sorted(directories)


def _normalize_dirs_for_zip(directories: Iterable[str], root_slug: str) -> list[str]:
    result: list[str] = []
    for d in directories:
        parts = [_sanitize_segment(p) for p in d.split("/")]
        parts = [p for p in parts if p]
        if not parts:
            continue
        result.append(f"{root_slug}/{'/'.join(parts)}/")
    return sorted(set(result))


def build_blueprint_zip(
    app_name: str,
    folder_structure: str,
    readme_markdown: str,
) -> tuple[io.BytesIO, str]:
    """
    Build an in-memory .zip containing README.md and empty starter folders
    matching the parsed ASCII folder_structure.
    """
    root_slug = slugify_name(app_name)
    filename = f"{root_slug}-blueprint.zip"

    parsed_dirs = parse_folder_tree(folder_structure)
    zip_dirs = _normalize_dirs_for_zip(parsed_dirs, root_slug)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        # Root directory entry
        zf.writestr(f"{root_slug}/", b"")

        # Generated README.md at repository root
        readme_bytes = readme_markdown.encode("utf-8")
        zf.writestr(f"{root_slug}/README.md", readme_bytes)

        # Empty starter folders matching folder_structure
        for dir_path in zip_dirs:
            info = zipfile.ZipInfo(dir_path)
            info.external_attr = 0o40755 << 16  # drwxr-xr-x
            zf.writestr(info, b"")

    buffer.seek(0)
    return buffer, filename
