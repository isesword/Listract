"""v4 extraction: DOM candidates -> candidate ranker -> page list/no-list model.

There is one decision path and no post-hoc rules:

    HTML -> candidates -> P(candidate is the main list)
         -> page vector (top candidates + page evidence)
         -> P(the main content is a list) -> list / no_list

The container shown to the caller is the highest candidate under a fixed
blend of model score and structural evidence (0.75 / 0.25).  The page status
does not use that blend; it uses the model-ranked candidates, exactly the
feature distribution the page model was trained on.

Only two questions are answered here: is the main content a list, and which
container holds it.  Entry semantics are left to the downstream rule layer.
Input is one HTML document, rendered or not; fetching is only the separate
``extract_url`` convenience and never changes what ``extract_html`` saw.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Any

from .features import (
    PAGE_META_KEYS, analyze_html, canonicalize_url, clean_title,
    feature_vector_v3, page_vector_v3,
)
from .fetch import FetchResult, browser_fetch, fetch_static
from .manifest import build_manifest, verify_click_entries
from .model import TreeEnsemble
from .production_gate import input_health, production_decision

def _model_dir() -> Path:
    """Locate the shared JSON model directory.

    Priority: explicit env var, repo ``model/``, model bundled in the
    ``listract`` wheel, legacy ``data_v4`` package data, current ``model/``.
    """
    env = os.environ.get("LIST_EXTRACT_MODEL_DIR", "").strip()
    here = Path(__file__).resolve()
    bundled = here.parents[1] / "listract" / "model"
    candidates = [
        Path(env) if env else None,
        here.parents[2] / "model",
        bundled,
        here.parent / "data_v4",
        Path.cwd() / "model",
    ]
    for candidate in candidates:
        if candidate is not None and (candidate / "ranker_v4.json").exists():
            return candidate
    return bundled


PACKAGE_DATA = _model_dir()
DEFAULT_RANKER = PACKAGE_DATA / "ranker_v4.json"
DEFAULT_PAGE = PACKAGE_DATA / "page_status_v4.json"
DEFAULT_POLICY = PACKAGE_DATA / "policy_v4.json"

STATUS_LIST = "list"
STATUS_NO_LIST = "no_list"
STATUS_MANUAL = "manual_check"   # compatibility only; v4 never emits it
STATUS_FETCH_ERROR = "fetch_error"
STATUS_RANK = {STATUS_LIST: 3, STATUS_NO_LIST: 1, STATUS_FETCH_ERROR: 0}

# v4 has two binary states.  The threshold lives in policy_v4.json and is
# read from host-grouped OOF; it is not an abstention band.
DEFAULT_THRESHOLD = 0.35
CONTAINER_MODEL_WEIGHT = 0.75


def load_policy(path: Path = DEFAULT_POLICY) -> dict[str, Any]:
    policy: dict[str, Any] = {"threshold": DEFAULT_THRESHOLD, "source": "", "score_calibration": []}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        policy["threshold"] = float(data.get("threshold", DEFAULT_THRESHOLD))
        policy["source"] = data.get("source", "")
        policy["score_calibration"] = data.get("score_calibration") or []
    return policy


class ListExtractor:
    def __init__(
        self,
        ranker: TreeEnsemble | None = None,
        page_model: TreeEnsemble | None = None,
        semantic_model: TreeEnsemble | None = None,       # accepted, unused
        semantic_click_model: TreeEnsemble | None = None, # accepted, unused
        templates: Any | None = None,                     # accepted, unused
        fetcher: Any | None = None,
        review_policy: Path | None = None,
    ) -> None:
        self.ranker = ranker or TreeEnsemble.load(DEFAULT_RANKER)
        self.page_model = page_model or TreeEnsemble.load(DEFAULT_PAGE)
        policy = load_policy(review_policy or DEFAULT_POLICY)
        self.threshold = float(policy["threshold"])
        self.score_calibration = policy.get("score_calibration") or []
        self._static = fetcher.static if fetcher else fetch_static
        self._browser = fetcher.browser if fetcher else browser_fetch

    # -- scoring ---------------------------------------------------------
    def _rank(self, analysis: dict[str, Any]) -> list[dict[str, Any]]:
        for c in analysis.get("candidates") or []:
            raw = float(self.ranker.score(feature_vector_v3(c, analysis)))
            c["model_score"] = round(self._calibrate(raw), 6)
        return sorted(analysis.get("candidates") or [], key=lambda c: float(c["model_score"]), reverse=True)

    def _calibrate(self, raw: float) -> float:
        cal = self.score_calibration
        if not cal:
            return raw
        xs = [float(x) for x, _ in cal]
        ys = [float(y) for _, y in cal]
        if raw <= xs[0]:
            return ys[0]
        if raw >= xs[-1]:
            return ys[-1]
        for i in range(1, len(xs)):
            if raw <= xs[i]:
                t = (raw - xs[i - 1]) / max(1e-12, xs[i] - xs[i - 1])
                return ys[i - 1] + t * (ys[i] - ys[i - 1])
        return raw

    def _status(self, analysis: dict[str, Any], ranked: list[dict[str, Any]]) -> dict[str, Any]:
        if not ranked:
            return {"page_status": STATUS_NO_LIST, "page_probs": {}, "list_prob": 0.0, "top_prob": 0.0}
        # No URL-shape gate: a channel root and an article detail can share
        # the same path pattern, so the decision comes from the DOM only.
        vec = page_vector_v3(analysis, ranked)
        probs = self.page_model.predict_proba(vec)
        classes = [str(c) for c in self.page_model.classes]
        page_probs = {c: round(float(p), 4) for c, p in zip(classes, probs)}
        list_prob = float(page_probs.get("1", page_probs.get(1, 0.0)))
        status = STATUS_LIST if list_prob >= self.threshold else STATUS_NO_LIST
        return {
            "page_status": status,
            "page_probs": page_probs,
            "list_prob": round(list_prob, 4),
            "top_prob": round(float(ranked[0].get("model_score") or 0.0), 4),
        }

    def _select_container(self, ranked: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Highest model+structure blend among candidates that have entries."""
        candidates = [c for c in ranked if c.get("entries") or c.get("samples")]
        if not candidates:
            return None
        def blended(c: dict[str, Any]) -> float:
            h = min(1.0, max(0.0, float(c.get("score") or 0.0) / 20.0))
            return CONTAINER_MODEL_WEIGHT * float(c.get("model_score") or 0.0) + (1.0 - CONTAINER_MODEL_WEIGHT) * h
        return max(candidates, key=blended)

    # -- public API ------------------------------------------------------
    def extract_html(
        self,
        raw: str,
        page_url: str,
        click_links: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        analysis = analyze_html(raw, page_url, click_links=click_links)
        if analysis:
            analysis['page_url'] = page_url
        if not analysis or not analysis.get("candidates"):
            result = self._empty_result(STATUS_NO_LIST, page_url, "未找到结构候选", analysis or {})
            result["list_manifest"] = build_manifest(result, raw, page_url)
            return result

        ranked = self._rank(analysis)
        meta = self._status(analysis, ranked)
        result = self._result(analysis, ranked, meta, page_url)
        result["list_manifest"] = build_manifest(result, raw, page_url)
        return result

    def extract_url(
        self,
        url: str,
        mode: str = "auto",
        follow_pages: bool = False,
        max_pages: int = 3,
        verify_links: bool = True,
    ) -> dict[str, Any]:
        result = self._extract_one(url, mode)
        if verify_links:
            verify_click_entries(result, result.get("url") or url)
        if follow_pages:
            result = self._follow_pages(result, mode, max_pages, verify_links)
        return result

    def _extract_one(self, url: str, mode: str = "auto") -> dict[str, Any]:
        if mode not in {"auto", "static", "browser"}:
            raise ValueError(f"unknown mode: {mode}")
        results = []
        if mode in {"auto", "static"}:
            static = self._static(url)
            if static.html:
                r = self.extract_html(static.html, static.final_url or url)
                r.update(_fetch_meta(static)); results.append(r)
            if mode == "static":
                return results[0] if results else {
                    **self._empty_result(STATUS_FETCH_ERROR, url, static.err or "静态抓取为空", {}),
                    **_fetch_meta(static),
                }
        browser = self._browser(url)
        if browser.html:
            r = self.extract_html(browser.html, browser.final_url or url)
            r.update(_fetch_meta(browser)); results.append(r)
        elif not results:
            results.append({**self._empty_result(STATUS_FETCH_ERROR, url, browser.err or "浏览器抓取为空", {}), **_fetch_meta(browser)})
        return max(results, key=_evidence)

    def _follow_pages(self, first: dict[str, Any], mode: str, max_pages: int, verify_links: bool) -> dict[str, Any]:
        next_url = ((first.get("list_manifest") or {}).get("pagination") or {}).get("next_page") or ""
        pages = [first]; seen = {first.get("url") or ""}
        while next_url and len(pages) < max(1, int(max_pages)) and next_url not in seen:
            seen.add(next_url)
            nxt = self._extract_one(next_url, mode)
            if verify_links:
                verify_click_entries(nxt, nxt.get("url") or next_url)
            if not nxt.get("list_manifest"):
                break
            pages.append(nxt)
            next_url = ((nxt.get("list_manifest") or {}).get("pagination") or {}).get("next_page") or ""
        best = max(pages, key=_evidence)
        combined = dict(best)
        entries, seen_entries = [], set()
        for p in pages:
            for e in p.get("entries") or []:
                u = (e.get("url") or "").strip()
                if u and u not in seen_entries:
                    seen_entries.add(u); entries.append(e)
        combined["entries"] = entries
        combined["pages"] = [{"url": p.get("url"), "status": p.get("status"), "list_prob": p.get("list_prob"),
                              "entry_count": len(p.get("entries") or [])} for p in pages]
        m = build_manifest(combined, raw=None, page_url=best.get("url") or "")
        m["pages"] = combined["pages"]
        m["pagination"] = ((pages[-1].get("list_manifest") or {}).get("pagination") or m.get("pagination") or {})
        m["complete"] = bool((pages[-1].get("list_manifest") or {}).get("complete", False))
        combined["list_manifest"] = m
        return combined

    def _result(
        self,
        analysis: dict[str, Any],
        ranked: list[dict[str, Any]],
        meta: dict[str, Any],
        page_url: str,
    ) -> dict[str, Any]:
        main = self._select_container(ranked) if meta["page_status"] == STATUS_LIST else None
        entries = _clean_entries((main or {}).get("entries") or (main or {}).get("samples") or [], page_url) if main else []
        if meta["page_status"] == STATUS_LIST and main is None:
            # A positive page with no candidate that carries entries is not a
            # usable list; the page model was trained on pages, not on
            # entry-level completeness.  The status reflects the page, while
            # the container is absent.
            status = STATUS_NO_LIST
            reason = "页面模型判为列表，但无可提取条目的结构容器"
        elif meta["page_status"] == STATUS_LIST:
            status = STATUS_LIST
            reason = "页面主内容是列表；容器由候选模型 + 结构分选出"
        else:
            status = STATUS_NO_LIST
            entries = []
            reason = "页面主内容不是列表（文章/导航/页脚/筛选/空栏目等）"
        out = {
            "status": status,
            "page_status": meta["page_status"],
            "page_probs": meta["page_probs"],
            "list_prob": meta["list_prob"],
            "top_prob": meta["top_prob"],
            "threshold": self.threshold,
            "semantic": "U",
            "semantic_probs": {},
            "semantic_top_prob": 0.0,
            "confidence": _confidence(status, float(meta["list_prob"]), float(meta["top_prob"])),
            "reason": reason,
            "review_cause": "",
            "url": page_url,
            "main": _candidate_meta(main) if main else None,
            "entries": entries,
            "candidates": [_candidate_meta(c) for c in ranked[:10]],
            "page": _page_meta(analysis),
        }
        out["production"] = production_decision(out)
        out["input_health"] = input_health(out)
        return out

    def _empty_result(self, status: str, page_url: str, reason: str, analysis: dict[str, Any]) -> dict[str, Any]:
        out = {
            "status": status, "page_status": STATUS_NO_LIST, "page_probs": {},
            "list_prob": 0.0, "top_prob": 0.0, "threshold": self.threshold,
            "semantic": "U", "semantic_probs": {}, "semantic_top_prob": 0.0,
            "confidence": "none", "reason": reason, "review_cause": "",
            "url": page_url, "main": None, "entries": [], "candidates": [],
            "page": _page_meta(analysis),
        }
        out["production"] = production_decision(out)
        out["input_health"] = input_health(out)
        return out


def _evidence(result: dict[str, Any]) -> tuple[int, float, float]:
    return (STATUS_RANK.get(str(result.get("status")), 0),
            float(result.get("list_prob") or 0.0),
            float((result.get("main") or {}).get("model_score") or 0.0))


def _confidence(status: str, list_prob: float, top_score: float) -> str:
    if status != STATUS_LIST:
        return "none"
    if list_prob >= 0.85 and top_score >= 0.5:
        return "high"
    return "medium"


def _candidate_meta(c: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "tag", "cls", "id", "family", "template_sig", "sig", "loose", "selector", "n",
        "score", "model_score", "date_ratio", "kw_ratio", "year_ratio", "detail_ratio",
        "ext_ratio", "uniq_ratio", "uniq_title_ratio", "title_len_std", "nav_ratio",
        "avg_len", "bl_score", "numeric_ratio", "share", "prior", "link_density",
        "text_density", "depth", "child_ratio", "is_table", "has_pagination", "pos",
        "raw_rank", "link_mode", "link_status", "click_entries", "ctx_landmark",
        "ctx_nav_tok", "ctx_footer_tok", "ctx_widget_tok", "dup_ratio", "section_ratio",
        "near_pagi", "more_link", "img_item_ratio", "short_item_ratio", "parent_cand",
    )
    out = {k: c.get(k) for k in keys if k in c}
    out["samples"] = c.get("samples", [])
    return out


def _page_meta(analysis: dict[str, Any]) -> dict[str, Any]:
    return {k: analysis.get(k) for k in PAGE_META_KEYS}


def _clean_entries(entries: list[dict[str, Any]], page_url: str) -> list[dict[str, Any]]:
    out, seen = [], set()
    for e in entries:
        url = e.get("url") or e.get("href") or ""
        title = clean_title(e.get("title") or "")
        if len(title) < 2:
            continue
        if not url:
            # A JS-only list can expose stable titles/dates with no href in
            # the static DOM.  Keep the row, mark the missing link; do not
            # invent a URL.
            if e.get("link_mode") != "text" or title in seen:
                continue
            seen.add(title)
            out.append({
                "title": title, "url": "", "date": e.get("date") or "",
                "year": e.get("year") or "", "kw": bool(e.get("kw") or False),
                "detail": bool(e.get("detail") or False), "external": False,
                "link_mode": "text", "link_status": "no_href",
            })
            continue
        url = canonicalize_url(page_url, url)
        if not url or url in seen:
            continue
        seen.add(url)
        out.append({
            "title": title, "url": url, "date": e.get("date") or "",
            "year": e.get("year") or "", "kw": bool(e.get("kw") or False),
            "detail": bool(e.get("detail") or False), "external": bool(e.get("external") or False),
            "link_mode": e.get("link_mode") or "", "link_status": e.get("link_status") or "",
        })
    return out


def _fetch_meta(f: FetchResult) -> dict[str, Any]:
    return {"fetch_mode": f.mode, "http_status": f.code, "final_url": f.final_url or f.url,
            "browser_error": f.err if f.mode == "browser" else ""}
