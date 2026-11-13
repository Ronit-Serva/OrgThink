from __future__ import annotations

import re
import json
from collections import defaultdict
from typing import Any


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "untitled-note"


def _yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)


def _render_frontmatter(metadata: dict[str, Any]) -> str:
    lines = ["---"]
    ordered_keys = [
        "note_id",
        "title",
        "slug",
        "themes",
        "created_at",
        "updated_at",
        "entry_count",
        "source",
        "summary",
        "confidence_flags",
    ]
    for key in ordered_keys:
        if key not in metadata:
            continue
        value = metadata[key]
        if isinstance(value, list):
            if not value:
                lines.append(f"{key}: []")
                continue
            lines.append(f"{key}:")
            for item in value:
                lines.append(f"  - {_yaml_scalar(item)}")
            continue
        lines.append(f"{key}: {_yaml_scalar(value)}")
    lines.append("---")
    return "\n".join(lines)


def render_topic_note(note: dict[str, Any], entries: list[dict[str, Any]]) -> str:
    confidence_flags = ["low_confidence_filing"] if any(entry["confidence"] < 0.75 for entry in entries) else []
    metadata = {
        "note_id": note["note_id"],
        "title": note["title"],
        "slug": note["slug"],
        "themes": note["themes"],
        "created_at": note["created_at"],
        "updated_at": note["updated_at"],
        "entry_count": len(entries),
        "source": "telegram",
        "summary": note.get("summary") or "",
        "confidence_flags": confidence_flags,
    }
    lines = [
        _render_frontmatter(metadata),
        f"# {note['title']}",
        "",
        "## Summary",
        note.get("summary") or "No summary yet.",
        "",
        "## Themes",
    ]
    if note["themes"]:
        lines.extend(f"- {theme}" for theme in note["themes"])
    else:
        lines.append("- uncategorized")

    lines.extend(["", "## Captured Thoughts"])
    for entry in entries:
        longest = max((len(m.group()) for m in re.finditer(r"`+", entry["raw_text"])), default=0)
        fence = "`" * max(3, longest + 1)
        lines.extend(
            [
                f"### Entry {entry['entry_id']}",
                f"- Captured at: {entry['captured_at']}",
                f"- Capture ID: {entry['capture_id']}",
                f"- Summary: {entry.get('summary') or 'No summary generated.'}",
                f"- Tags: {', '.join(entry['tags']) if entry['tags'] else 'none'}",
                f"- Themes: {', '.join(entry['themes']) if entry['themes'] else 'uncategorized'}",
                "",
                fence + "text",
                entry["raw_text"],
                fence,
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def render_index(notes: list[dict[str, Any]], entry_counts: dict[str, int],
                 entries_by_note: dict[str, list[dict[str, Any]]] | None = None) -> str:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for note in notes:
        theme = note["theme_folder"] or "uncategorized"
        grouped[theme].append(note)

    lines = [
        "# OrgThink Index",
        "",
        "Canonical topic notes grouped by theme.",
    ]
    for theme in sorted(grouped):
        lines.extend(["", f"## {theme.title()}"])
        theme_notes = sorted(grouped[theme], key=lambda item: item["title"].lower())
        for note in theme_notes:
            entry_count = entry_counts.get(note["note_id"], 0)
            lines.append(
                f"- [{note['title']}]({note['theme_folder']}/{note['slug']}.md) | note_id={note['note_id']} | "
                f"updated={note['updated_at']} | entries={entry_count} | "
                f"summary={note.get('summary') or 'No summary yet.'}"
            )
            for entry in (entries_by_note or {}).get(str(note["note_id"]), []):
                signal = {
                    "entry_id": entry["entry_id"],
                    "note_id": note["note_id"],
                    "capture_id": entry.get("capture_id", ""),
                    "summary": entry.get("summary") or "",
                    "themes": entry.get("themes", []),
                    "tags": entry.get("tags", []),
                }
                # Escape comment delimiters while preserving the JSON value.
                encoded = json.dumps(signal, ensure_ascii=False).replace("-->", "--\\u003e")
                lines.append(f"<!-- orgthink-evidence {encoded} -->")
    return "\n".join(lines).rstrip() + "\n"


def append_log_entry(existing_content: str, entry: dict[str, str]) -> str:
    if f"capture_id={entry['capture_id']} |" in existing_content:
        return existing_content
    lines = []
    if existing_content.strip():
        lines.append(existing_content.rstrip())
    else:
        lines.extend(
            [
                "# OrgThink Log",
                "",
                "Append-only operational log for wiki filing and sync events.",
            ]
        )
    lines.extend(
        [
            "",
            (
                f"- {entry['timestamp']} | operation={entry['operation_type']} | "
                f"capture_id={entry['capture_id']} | note_id={entry['note_id']} | "
                f"title={entry['note_title']} | {entry['description']}"
            ),
        ]
    )
    return "\n".join(lines).rstrip() + "\n"
