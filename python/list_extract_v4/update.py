"""Minimal update-diff primitives for the daily/weekly strategy.

The extractor only produces list entries.  This module keeps the part that
decides what is actually new:

- daily: title + canonical URL (new URL is the update signal);
- weekly: content fingerprint for the same URL (title/date edits).
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable


def entry_key(entry: dict[str, Any]) -> str:
    return (entry.get("url") or "").strip()


def _sorted_entries(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        (e for e in entries if entry_key(e)),
        key=lambda e: (entry_key(e), e.get("title") or ""),
    )


def diff_new(previous: list[dict[str, Any]], current: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Entries whose canonical URL did not exist in the previous snapshot."""
    old = {entry_key(e) for e in previous}
    return [e for e in _sorted_entries(current) if entry_key(e) not in old]


def diff_same_url(
    previous: list[dict[str, Any]],
    current: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Same URL but title/date changed; use this for weekly review, not daily alerts."""
    old = {entry_key(e): e for e in previous}
    changed = []
    for e in _sorted_entries(current):
        before = old.get(entry_key(e))
        if not before:
            continue
        if (before.get("title") or "") != (e.get("title") or "") or (before.get("date") or "") != (e.get("date") or ""):
            changed.append({"before": before, "after": e})
    return changed


def content_fingerprint(entries: list[dict[str, Any]]) -> str:
    """Stable hash of the list's order-sensitive content.

    This is intentionally cheap and deterministic; it is not a page-body hash.
    """
    normalized = [
        {
            "url": entry_key(e),
            "title": (e.get("title") or "").strip(),
            "date": (e.get("date") or "").strip(),
        }
        for e in _sorted_entries(entries)
    ]
    raw = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
