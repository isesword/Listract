"""HTTP and Playwright fallbacks."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import requests
import urllib3

urllib3.disable_warnings()

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@dataclass
class FetchResult:
    url: str
    final_url: str = ""
    code: int = 0
    html: str = ""
    mode: str = "static"
    err: str = ""
    frames: list[dict[str, str]] = field(default_factory=list)
    click_links: dict[str, dict[str, Any]] = field(default_factory=dict)
    click_candidate: dict[str, Any] = field(default_factory=dict)


def fetch_static(url: str, timeout: int = 15) -> FetchResult:
    session = requests.Session()
    session.headers.update({"User-Agent": UA})
    try:
        resp = session.get(url, timeout=timeout, verify=False, allow_redirects=True)
        resp.encoding = resp.apparent_encoding or resp.encoding
        return FetchResult(
            url=url,
            final_url=resp.url,
            code=resp.status_code,
            html=resp.text or "",
            mode="static",
        )
    except Exception as exc:
        return FetchResult(url=url, final_url=url, err=f"{type(exc).__name__}: {exc}", mode="static")


def browser_fetch(
    url: str,
    timeout: int = 25,
    wait_ms: int = 5000,
    resolve_clicks: bool = False,
    click_max_rows: int | None = None,
) -> FetchResult:
    """Playwright fallback.  Imports playwright lazily so static mode stays light.

    ``resolve_clicks`` enables the generic click-only link resolver for pages
    whose rows have no ``<a href>``.  The main DOM is captured before clicking;
    the returned ``click_links`` map is keyed by the same script-stripped XPath
    tree used by ``analyze_html``.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        return FetchResult(url=url, final_url=url, err=f"playwright import: {exc}", mode="browser")

    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="chrome", headless=True)
            except Exception:
                browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                ignore_https_errors=True,
                viewport={"width": 1440, "height": 900},
                user_agent=UA,
            )
            page = context.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
            except Exception:
                # A slow page may still have a usable DOM.
                pass
            page.wait_for_timeout(wait_ms)
            html = page.content()
            final_url = page.url
            frames: list[dict[str, str]] = []
            for fr in page.frames:
                try:
                    content = fr.content()
                except Exception:
                    continue
                if content:
                    frames.append({"url": fr.url or final_url, "html": content})
            click_links: dict[str, dict[str, Any]] = {}
            click_candidate: dict[str, Any] = {}
            if resolve_clicks and html:
                try:
                    from .click_resolver import (
                        find_clickable_lists,
                        is_relevant_click_candidate,
                        resolve_click_candidate,
                    )
                    from .features import norm_text

                    candidates = find_clickable_lists(html, max_results=3)
                    body_text = ""
                    try:
                        body_text = norm_text(page.locator("body").inner_text(timeout=3000))
                    except Exception:
                        pass
                    for cand in candidates:
                        if not is_relevant_click_candidate(cand, body_text):
                            continue
                        links = resolve_click_candidate(page, final_url, cand, max_rows=click_max_rows)
                        if any(v.get("link_status") == "resolved" for v in links.values()):
                            click_links = links
                            click_candidate = {k: v for k, v in cand.items() if k != "rows"}
                            break
                except Exception:
                    # Click resolution must never turn a fetch into a hard error.
                    click_links = {}
                    click_candidate = {}
            browser.close()
            return FetchResult(
                url=url,
                final_url=final_url,
                code=200 if html else 0,
                html=html,
                mode="browser",
                frames=frames[:20],
                click_links=click_links,
                click_candidate=click_candidate,
            )
    except Exception as exc:
        return FetchResult(url=url, final_url=url, err=f"{type(exc).__name__}: {exc}", mode="browser")
