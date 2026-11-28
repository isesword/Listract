"""List manifest v3.2: the durable shape downstream update discovery consumes.

A list page is no longer just ``entries``.  The manifest records:
- where the list is (selector / page),
- how the rows became links (href / click / mixed),
- whether the list is complete (next page / load more still pending),
- link health after verification,
- a stable fingerprint for diffing.

Page status is one of ``list`` / ``no_list`` / ``manual_check`` /
``fetch_error``.  ``semantic`` (S / M / N) is a hint for the rule layer and
never changes the status; ``review_cause`` says why a page went to review.

No site names and no fixed selectors live here.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Iterable

import requests
from lxml import html as LH

from .features import canonicalize_url, clean_title, domain_of, dom_path, norm_text
from .update import content_fingerprint

NEXT_RE = re.compile(r"下一页|下页|后页|next\b|older\b", re.I)
LOAD_MORE_RE = re.compile(r"加载更多|查看更多|load\s*more|show\s*more", re.I)
MORE_RE = re.compile(r"更多|more\b", re.I)
NEXT_CLASS_RE = re.compile(r"next|pager-next|page-next", re.I)
MORE_CLASS_RE = re.compile(r"load.?more|view.?more|show.?more|more-btn", re.I)
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36"
)


def _clean(raw: str) -> Any:
    d = LH.fromstring(raw)
    for bad in d.xpath("//script|//style|//noscript"):
        parent = bad.getparent()
        if parent is not None:
            parent.remove(bad)
    return d


def _first_anchor(d: Any, pattern: re.Pattern[str], class_pattern: re.Pattern[str] | None = None) -> tuple[str, str, Any]:
    """Find the first anchor matching text/rel/class; return (text, href, elem)."""
    for a in d.xpath("//a[@href]"):
        try:
            text = norm_text(a.text_content())
            href = (a.get("href") or "").strip()
            rel = (a.get("rel") or "").lower()
            cls = (a.get("class") or "")
            if not href or href.startswith(("javascript:", "#")):
                continue
            if pattern.search(text) or (class_pattern and class_pattern.search(cls)) or (class_pattern and rel == "next"):
                return text, href, a
        except Exception:
            continue
    return "", "", None


def find_pagination(raw: str, base_url: str) -> dict[str, Any]:
    """Detect the next-page anchor and a load-more control.

    Detection is structural/textual evidence only; it does not follow or click.
    The caller can choose to follow ``next_page`` later.
    """
    empty = {
        "next_page": "",
        "load_more": False,
        "load_more_selector": "",
        "has_pagination": False,
        "source": "",
    }
    if not raw:
        return empty
    try:
        d = _clean(raw)
    except Exception:
        return empty
    next_text, next_href, _next_el = _first_anchor(d, NEXT_RE, NEXT_CLASS_RE)
    next_page = canonicalize_url(base_url, next_href) if next_href else ""

    load_text, load_href, load_el = _first_anchor(d, LOAD_MORE_RE, MORE_CLASS_RE)
    load_more = False
    load_more_selector = ""
    if load_text and load_href:
        load_more = True
        load_more_selector = dom_path(load_el) if load_el is not None else ""
    if not load_more:
        for el in d.xpath("//*[@class or @id]"):
            cls = " ".join((el.get("class") or "").split())
            eid = el.get("id") or ""
            txt = norm_text(el.text_content())
            text_more = bool(txt and len(txt) <= 12 and LOAD_MORE_RE.search(txt))
            if MORE_CLASS_RE.search(cls) or MORE_CLASS_RE.search(eid) or text_more:
                if el.tag in {"button", "span", "a", "li"} and (txt or cls or eid):
                    load_more = True
                    load_more_selector = dom_path(el)
                    break
    if next_page:
        source = "next_anchor"
    elif load_more:
        source = "load_more"
    else:
        source = ""
    return {
        "next_page": next_page,
        "load_more": load_more,
        "load_more_selector": load_more_selector[:200],
        "has_pagination": bool(next_page or load_more),
        "source": source,
    }


def _entry_links(entries: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = {"total": 0, "href": 0, "click": 0, "click_linkless": 0, "verified": 0, "unverified": 0}
    for e in entries:
        counts["total"] += 1
        mode = (e.get("link_mode") or "").strip()
        if mode == "click":
            counts["click"] += 1
            if (e.get("link_status") or "") == "linkless" or not e.get("url"):
                counts["click_linkless"] += 1
        else:
            counts["href"] += 1
        if e.get("verify_status") == "verified":
            counts["verified"] += 1
        elif e.get("verify_status") == "unverified":
            counts["unverified"] += 1
    return counts


def build_manifest(
    result: dict[str, Any],
    raw: str | None = None,
    page_url: str | None = None,
) -> dict[str, Any]:
    """Build a manifest from an extraction result.

    ``raw`` is optional: without HTML, pagination is derived from the main
    candidate's ``has_pagination`` flag only; with HTML, next/load-more links
    are resolved and recorded.
    """
    main = result.get("main") or {}
    entries = result.get("entries") or []
    page = page_url or result.get("url") or ""
    pagination = find_pagination(raw or "", page)
    if not raw:
        pagination["has_pagination"] = bool(main.get("has_pagination"))
    selector = main.get("selector") or ""
    entry_kind = "none"
    if entries:
        modes = {(e.get("link_mode") or "").strip() for e in entries}
        entry_kind = "click" if modes == {"click"} else "mixed" if "click" in modes else "href"
    manifest_id = hashlib.sha1(f"{page}|{selector}".encode("utf-8")).hexdigest()[:16]
    link_status = _entry_links(entries)
    return {
        "version": "v3.2",
        "manifest_id": manifest_id,
        "page_url": page,
        "status": result.get("status", ""),
        "page_status": result.get("page_status", ""),
        "semantic": result.get("semantic", ""),
        "review_cause": result.get("review_cause", ""),
        "list_prob": result.get("list_prob", ""),
        "list_selector": selector,
        "entry_kind": entry_kind,
        "n": int(main.get("n") or len(entries)),
        "entry_count": len(entries),
        "entries": [
            {
                "title": e.get("title", ""),
                "url": e.get("url", ""),
                "date": e.get("date", ""),
                "link_mode": e.get("link_mode", ""),
                "link_status": e.get("link_status", ""),
                "verify_status": e.get("verify_status", ""),
            }
            for e in entries
        ],
        "link_status": link_status,
        "pagination": pagination,
        "complete": not bool(pagination.get("next_page") or pagination.get("load_more") or (pagination.get("has_pagination") and not raw)),
        "confidence": result.get("confidence", ""),
        "fingerprint": content_fingerprint(entries),
        "evidence": [
            x for x in (
                "repeat_rows" if entries else "",
                f"click_resolved={link_status['click']}" if link_status["click"] else "",
                "has_next_page" if pagination.get("next_page") else "",
                "has_load_more" if pagination.get("load_more") else "",
                "link_verified" if link_status["verified"] else "",
                "link_unverified" if link_status["unverified"] else "",
            ) if x
        ],
    }


def _page_title(raw: str) -> str:
    if not raw:
        return ""
    try:
        d = LH.fromstring(raw)
        t = d.xpath("//title")
        return norm_text(t[0].text_content()) if t else ""
    except Exception:
        return ""


def _title_overlap(a: str, b: str) -> float:
    """Cheap character bigram overlap for Chinese/short titles."""
    aa = re.sub(r"\s+", "", clean_title(a))
    bb = re.sub(r"\s+", "", clean_title(b))
    if not aa or not bb:
        return 0.0
    grams_a = {aa[i:i + 2] for i in range(max(1, len(aa) - 1))}
    grams_b = {bb[i:i + 2] for i in range(max(1, len(bb) - 1))}
    if not grams_a or not grams_b:
        return 0.0
    return len(grams_a & grams_b) / max(1, len(grams_a | grams_b))


def verify_link(url: str, title: str, list_url: str, timeout: int = 8) -> dict[str, Any]:
    """GET a resolved detail URL and return a verification record.

    Deliberately conservative: network failures are ``unverified``, not
    silently treated as valid; only HTTP faults are marked broken.
    """
    if not url:
        return {"verify_status": "unverified", "reason": "empty_url"}
    try:
        r = requests.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers={"User-Agent": UA},
        )
    except Exception as exc:
        return {
            "verify_status": "unverified",
            "reason": f"{type(exc).__name__}: {exc}"[:200],
            "http_status": 0,
            "final_url": "",
        }
    final = r.url or url
    page_title = _page_title(r.text or "")
    same_domain = domain_of(final) == domain_of(list_url) if list_url else True
    overlap = _title_overlap(title, page_title)
    ok_http = 200 <= int(r.status_code) < 400
    if not ok_http:
        status = "broken"
        reason = f"http_{r.status_code}"
    elif not same_domain and overlap < 0.25:
        status = "unverified"
        reason = "cross_domain_title_mismatch"
    else:
        status = "verified"
        reason = "http_ok"
    return {
        "verify_status": status,
        "reason": reason,
        "http_status": int(r.status_code),
        "final_url": final,
        "page_title": page_title[:200],
        "title_overlap": round(overlap, 3),
        "same_domain": bool(same_domain),
    }


def verify_click_entries(
    result: dict[str, Any],
    list_url: str | None = None,
    timeout: int = 8,
    max_links: int | None = None,
) -> dict[str, int]:
    """Verify click-resolved rows and mutate result entries/manifest.

    Only click rows are verified by default: static hrefs are already explicit
    and verifying every one of 10k entries would turn extraction into a
    crawler.  A caller can pass ``max_links`` to bound the work.
    """
    entries = result.get("entries") or []
    list_url = list_url or result.get("url") or ""
    counts = {"checked": 0, "verified": 0, "unverified": 0, "broken": 0}
    for e in entries:
        if (e.get("link_mode") or "") != "click":
            continue
        if max_links and counts["checked"] >= max_links:
            break
        if (e.get("link_status") or "") == "linkless" or not e.get("url"):
            continue
        v = verify_link(e["url"], e.get("title") or "", list_url, timeout=timeout)
        e.update(v)
        counts["checked"] += 1
        counts[v.get("verify_status") or "unverified"] = counts.get(v.get("verify_status") or "unverified", 0) + 1
    result["link_verification"] = counts
    m = result.get("list_manifest")
    if m:
        m["link_status"] = _entry_links(entries)
        if counts["checked"]:
            m["evidence"] = list(dict.fromkeys(
                list(m.get("evidence") or []) + (
                    ["link_verified"] if counts["verified"] else ["link_unverified"]
                )
            ))
    return counts


def diff_manifest(old: dict[str, Any] | None, new: dict[str, Any]) -> dict[str, Any]:
    """Daily/weekly manifest diff.

    - entry added/removed: daily signal, keyed by URL;
    - title/date change on same URL: weekly signal;
    - selector / entry kind / pagination change: structural signal.
    """
    old = old or {}
    old_entries = old.get("entries") or []
    new_entries = new.get("entries") or []
    old_map = {(e.get("url") or ""): e for e in old_entries if e.get("url")}
    new_map = {(e.get("url") or ""): e for e in new_entries if e.get("url")}
    added = [e for u, e in new_map.items() if u not in old_map]
    removed = [e for u, e in old_map.items() if u not in new_map]
    changed = []
    for u, e in new_map.items():
        before = old_map.get(u)
        if not before:
            continue
        if (before.get("title") or "") != (e.get("title") or "") or (before.get("date") or "") != (e.get("date") or ""):
            changed.append({"before": before, "after": e})
    structural = []
    old_sig = (old.get("list_selector") or "", old.get("entry_kind") or "")
    new_sig = (new.get("list_selector") or "", new.get("entry_kind") or "", new.get("page_status") or "")
    if old_sig != new_sig[:2]:
        structural.append({"before": list(old_sig), "after": list(new_sig[:2])})
    old_page = old.get("pagination") or {}
    new_page = new.get("pagination") or {}
    if bool(old_page.get("next_page")) != bool(new_page.get("next_page")) or bool(old_page.get("load_more")) != bool(new_page.get("load_more")):
        structural.append({"pagination_before": old_page, "pagination_after": new_page})
    return {
        "manifest_id": new.get("manifest_id", ""),
        "added": added,
        "removed": removed,
        "same_url_changed": changed,
        "structural": structural,
        "old_fingerprint": old.get("fingerprint", ""),
        "new_fingerprint": new.get("fingerprint", ""),
    }
