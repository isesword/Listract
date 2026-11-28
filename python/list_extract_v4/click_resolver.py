"""Generic click-only list resolver.

Some list rows are ``div``/``li`` elements with no ``<a href>``: the detail URL
only exists after the row's click handler runs (``window.open``, Vue router,
``location.href``, ...).  This module discovers such repeated rows structurally
and resolves the final URL with a trusted Playwright click.

There are no school names, domains or fixed selectors here.
"""
from __future__ import annotations

import re
import time
from typing import Any
from urllib.parse import urlparse

from lxml import html as LH

from .features import (
    DATE_RE,
    SCORE_RE,
    _boilerplate_score,
    canonicalize_url,
    clean_title,
    norm_text,
    textlen,
)

SKIP_TAGS = {
    "head", "html", "body", "script", "style", "noscript",
    "nav", "header", "footer", "aside",
}


def _clean_tree(raw: str) -> Any:
    d = LH.fromstring(raw)
    for bad in d.xpath("//script|//style|//noscript"):
        parent = bad.getparent()
        if parent is not None:
            parent.remove(bad)
    return d


def _text_len(s: str) -> int:
    return len(re.sub(r"\s+", "", s or ""))


def find_clickable_lists(raw: str, max_results: int = 5) -> list[dict[str, Any]]:
    """Return repeated href-less row groups, ordered by structural score.

    A row group is a set of sibling children sharing a class signature.  It is
    click-only when almost none of the rows contain an ``<a href>`` and the
    rows carry title/date-sized text.
    """
    d = _clean_tree(raw)
    page_text = norm_text(d.text_content())
    page_len = max(1, textlen(page_text))
    out: list[dict[str, Any]] = []
    for el in d.iter():
        if not isinstance(el.tag, str) or el.tag in SKIP_TAGS:
            continue
        kids = [c for c in el if isinstance(c.tag, str)]
        if len(kids) < 3:
            continue
        groups: dict[tuple[str, tuple[str, ...]], list[Any]] = {}
        for child in kids:
            key = (child.tag, tuple(sorted((child.get("class") or "").split())))
            groups.setdefault(key, []).append(child)
        specs: list[tuple[Any, list[Any], bool]] = [
            (key, group, False) for key, group in groups.items() if len(group) >= 3
        ]
        # Loose fallback only when exact classes are too fragmented.  If one
        # exact group already covers most children, mixing breadcrumbs or
        # "view more" rows into it would corrupt the row count.
        largest_exact = max((len(g) for g in groups.values()), default=0)
        if largest_exact < 3:
            by_tag: dict[str, list[Any]] = {}
            for child in kids:
                by_tag.setdefault(child.tag, []).append(child)
            for tag, group in by_tag.items():
                if len(group) >= 3:
                    specs.append((f"LOOSE|{tag}", group, True))
        for key, rows, loose in specs:
            hrefs = sum(len(r.xpath(".//a[@href]")) for r in rows)
            if hrefs > max(1, len(rows) * 0.2):
                continue
            texts = [norm_text(r.text_content()) for r in rows]
            lens = [_text_len(t) for t in texts]
            if not lens or sum(lens) / len(lens) < 8:
                continue
            dates = sum(1 for t in texts if DATE_RE.search(t))
            date_ratio = dates / len(rows)
            titleish = sum(1 for t in texts if len(clean_title(re.sub(DATE_RE, "", t))) >= 6)
            share = textlen(el.text_content()) / page_len
            bl = _boilerplate_score(el)
            if share > 0.85 or bl > 3:
                continue
            score = 4 * min(len(rows), 10) + 2 * dates + titleish
            if date_ratio >= 0.4:
                score += 3
            score -= 2 * bl
            out.append({
                "container_xpath": d.getroottree().getpath(el),
                "container_tag": el.tag,
                "container_class": (el.get("class") or "")[:120],
                "selector_path": _selector_path(el),
                "n": len(rows),
                "date_ratio": round(date_ratio, 3),
                "avg_len": round(sum(lens) / len(lens), 1),
                "share": round(share, 3),
                "loose": loose,
                "score": round(score, 1),
                "rows": [
                    {
                        "xpath": d.getroottree().getpath(r),
                        "tag": r.tag,
                        "class": (r.get("class") or "")[:120],
                        "text": t[:300],
                        "title": clean_title(re.sub(DATE_RE, "", t)),
                        "date": (DATE_RE.search(t).group(0) if DATE_RE.search(t) else ""),
                    }
                    for r, t in zip(rows, texts)
                ],
            })
    seen: set[str] = set()
    final: list[dict[str, Any]] = []
    for c in sorted(out, key=lambda x: x["score"], reverse=True):
        if c["container_xpath"] in seen:
            continue
        seen.add(c["container_xpath"])
        final.append(c)
    return final[:max_results]


def _selector_path(el: Any) -> str:
    """Compact selector used only for display/gold alignment."""
    parts: list[str] = []
    cur = el
    while cur is not None and isinstance(cur.tag, str) and len(parts) < 4:
        bit = cur.tag
        if cur.get("id"):
            bit += f"#{cur.get('id')}"
        elif cur.get("class"):
            bit += "." + ".".join((cur.get("class") or "").split()[:2])
        parts.append(bit)
        cur = cur.getparent()
    return " > ".join(reversed(parts))


def is_relevant_click_candidate(candidate: dict[str, Any], page_text: str = "") -> bool:
    """Cheap business gate before spending clicks.

    A click-only group should look like an article/score list, not a homepage
    news carousel or a map filter.  This is a content/structural signal, not a
    site rule; the downstream page-status and semantic models still decide.
    """
    if int(candidate.get("n") or 0) < 4:
        return False
    if float(candidate.get("date_ratio") or 0) < 0.5:
        return False
    if float(candidate.get("avg_len") or 0) < 10:
        return False
    group_text = " ".join(r.get("text") or "" for r in candidate.get("rows") or [])
    return bool(SCORE_RE.search(group_text) or SCORE_RE.search(page_text[:3000]))


def _click_target(page: Any, row_xpath: str) -> tuple[str, str]:
    """Return (url, target_kind) for one row; no fake URL is produced."""
    target = page.locator("xpath=" + row_xpath)
    before = page.url
    popups: list[Any] = []

    def on_popup(p: Any) -> None:
        popups.append(p)

    page.once("popup", on_popup)
    try:
        target.click(timeout=5000)
        page.wait_for_timeout(1800)
        if popups:
            p = popups[0]
            try:
                p.wait_for_load_state("domcontentloaded", timeout=5000)
            except Exception:
                pass
            url = p.url
            try:
                p.close()
            except Exception:
                pass
            if url and url != "about:blank":
                return url, "row"
        if page.url != before:
            return page.url, "row"
    except Exception:
        pass
    # A handler can be on a nested title node instead of the row itself.
    for xp in (
        ".//span[@title or @aria-label]",
        ".//span[normalize-space()]",
        ".//p[normalize-space()]",
        ".//a",
        ".//div[normalize-space()]",
    ):
        try:
            child = target.locator("xpath=" + xp).first
            if child.count() == 0:
                continue
        except Exception:
            continue
        popups.clear()
        page.once("popup", on_popup)
        before2 = page.url
        try:
            child.click(timeout=5000)
            page.wait_for_timeout(1800)
            if popups:
                p = popups[0]
                try:
                    p.wait_for_load_state("domcontentloaded", timeout=5000)
                except Exception:
                    pass
                url = p.url
                try:
                    p.close()
                except Exception:
                    pass
                if url and url != "about:blank":
                    return url, "child"
            if page.url != before2:
                return page.url, "child"
        except Exception:
            continue
    return "", "none"


def _restore(page: Any, base_url: str) -> None:
    if page.url.split("#")[0] == base_url.split("#")[0]:
        return
    try:
        page.go_back(timeout=10000)
        page.wait_for_timeout(1000)
    except Exception:
        try:
            page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1500)
        except Exception:
            pass


def resolve_click_candidate(
    page: Any,
    base_url: str,
    candidate: dict[str, Any],
    max_rows: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Click every row in one candidate and return a row-xpath -> link map.

    A row whose click produces no URL is recorded as ``linkless``; it is never
    assigned an invented detail URL.  The main page is restored after same-tab
    navigation, and popup pages are closed immediately.
    """
    links: dict[str, dict[str, Any]] = {}
    rows = candidate.get("rows") or []
    if max_rows is not None:
        rows = rows[:max_rows]
    for row in rows:
        _restore(page, base_url)
        url, target_kind = _click_target(page, row["xpath"])
        title = clean_title(row.get("title") or row.get("text") or "")
        date = row.get("date") or ""
        if url:
            url = canonicalize_url(base_url, url)
            status = "resolved"
        else:
            status = "linkless"
        links[row["xpath"]] = {
            "title": title[:200],
            "date": date,
            "url": url,
            "link_mode": "click",
            "link_status": status,
            "target": target_kind,
        }
    _restore(page, base_url)
    return links
