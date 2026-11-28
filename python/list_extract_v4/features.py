"""DOM-only list candidate generation.

No site-specific selectors live here.  A candidate is a repeated sibling group
(``ul/li``, ``table/tr``, ``div/div`` or even ``div/a``) plus a small set of
structural features.  Ranking is a separate concern (see ``ranker.py``).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from lxml import html as LH

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DATE_RE = re.compile(
    r"20(?:1[5-9]|2[0-7])[-/.年]\s?\d{1,2}(?:[-/.月]\s?\d{0,2})?"
)
YEAR_RE = re.compile(r"20(?:1[5-9]|2[0-7])")
SCORE_RE = re.compile(r"录取|分数|投档|最低|最高|位次|分数线|招生计划|控制线|计划数|省控线")
DETAIL_RE = re.compile(
    r"(/info/|/article/|/content/|/detail/|/news/|/202\d/|page\.htm|\.shtml|\.html|id=|aid=)"
)
NUM_RE = re.compile(r"^\d{1,6}(\.\d+)?$")
BOILER_RE = re.compile(
    r"(header|footer|nav|menu|sidebar|side|breadcrumb|crumb|copyright|friend|link|"
    r"recommend|hot|banner|search|pagination|topbar|toolbar|quick|quicklink|subnav|submenu)"
)
NAV_WORDS = {
    "首页", "学校首页", "招生首页", "招生信息", "招生信息网", "本科招生网", "通知公告",
    "招生动态", "报考指南", "专业介绍", "联系我们", "更多", "详情", "查看", "下一页",
    "上一页", "尾页", "返回", "搜索", "登录",
}
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "from", "spm", "share_token", "share", "timestamp", "_t", "tdsourcetag",
}
PROVINCES = (
    "北京 天津 河北 山西 内蒙古 辽宁 吉林 黑龙江 上海 江苏 浙江 安徽 福建 江西 "
    "山东 河南 湖北 湖南 广东 广西 海南 重庆 四川 贵州 云南 西藏 陕西 甘肃 "
    "青海 宁夏 新疆"
).split()

FEATURE_NAMES = (
    "log_n", "uniq", "date", "kw", "year", "detail", "ext", "nav", "avg_len",
    "bl", "numeric", "share", "prior", "link_density", "text_density", "depth",
    "child_ratio", "is_table", "has_pagination", "pos", "heuristic",
)

LEADING_DATE_RE = re.compile(
    r"^\s*[\[\(【]?\s*(?:"
    r"20\d{2}[-/.年]\s*\d{1,2}(?:[-/.月]\s*\d{1,2})?"
    r"|\d{1,2}\s+20\d{2}[-/.年]\d{1,2}"
    r")\s*[\]\)】]?\s*"
)
TITLE_DATE_TAIL_RE = re.compile(
    r"\s*[\(（\[]?\s*20(?:1[5-9]|2[0-7])[-/.年]\s*\d{1,2}(?:[-/.月]\s*\d{1,2})?\s*[\)）\]]?\s*$"
)
TITLE_TIME_TAIL_RE = re.compile(r"\s+\d{1,2}:\d{2}(?::\d{2})?\s*$")


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def norm_cls(cls: str) -> str:
    """Normalize CMS classes such as ``news n1`` / ``news n2`` into one family."""
    tokens = re.split(r"\s+", (cls or "").lower().strip())
    keep: list[str] = []
    for token in tokens:
        if not token:
            continue
        base = re.sub(r"\d+$", "", token)
        # Drop position/hash-like leftovers and dynamic state classes.
        if not base or len(base) < 2:
            continue
        if re.search(r"\d", base):
            continue
        if base in {
            "odd", "even", "first", "last", "active", "selected", "current",
            "on", "hover", "open", "show", "hide",
        }:
            continue
        keep.append(base)
    return " ".join(sorted(set(keep)))


def node_sig(el: Any) -> str:
    cls = norm_cls(el.get("class", ""))
    kids = [c.tag for c in el if isinstance(c.tag, str)]
    return f"{el.tag}|{cls}|{','.join(kids[:6])}"


def family_sig(el: Any) -> str:
    """Soft template family key.  This is a DOM shape, not a site rule."""
    return node_sig(el)


def textlen(s: str) -> int:
    return len(re.sub(r"\s+", "", s or ""))


def domain_of(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return ""


def canonicalize_url(base_url: str, href: str) -> str:
    """Absolute URL with tracking params and fragments removed.

    Query order is sorted so the same CMS article maps to one update key.
    """
    if not href:
        return ""
    absolute = urljoin(base_url, href.strip())
    parsed = urlparse(absolute)
    query = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in TRACKING_PARAMS
    ]
    query.sort()
    return urlunparse((
        parsed.scheme.lower() or "http",
        parsed.netloc.lower(),
        parsed.path,
        parsed.params,
        urlencode(query, doseq=True),
        "",
    ))


def clean_title(title: str) -> str:
    s = norm_text(title)
    s = LEADING_DATE_RE.sub("", s)
    s = TITLE_DATE_TAIL_RE.sub("", s)
    s = TITLE_TIME_TAIL_RE.sub("", s)
    return norm_text(s)


def best_anchor(entry: Any) -> tuple[str, str]:
    """Return (title, raw_href) for an entry, including direct ``a`` entries."""
    anchors = [a for a in entry.xpath(".//a[@href]") if isinstance(a.tag, str)]
    if entry.tag == "a" and (entry.get("href") or "").strip():
        anchors = [entry] + anchors
    best = None
    best_score = -1
    for a in anchors:
        title = norm_text(a.text_content())
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("javascript:", "#")):
            continue
        score = (
            len(title)
            + (10 if DETAIL_RE.search(href) else 0)
            + (5 if SCORE_RE.search(title) else 0)
            + (5 if YEAR_RE.search(title) else 0)
        )
        if len(title) >= 4 and score > best_score:
            best, best_score = a, score
    if best is None:
        # A row may link only an icon/arrow and put its title in a sibling
        # span.  Keep the href so the caller can recover the title.
        best = next((a for a in anchors if (a.get("href") or "").strip()), None)
    if best is None:
        return "", ""
    title = clean_title(best.text_content())
    if not title:
        # Card lists often link an image and put the title in a sibling
        # heading.  The href is still the row's target; take the longest
        # heading-like text inside the row as its title.
        heads = [norm_text(h.text_content()) for h in entry.xpath(".//h1|.//h2|.//h3|.//h4|.//h5|.//h6|.//span|.//p")
                 if isinstance(h.tag, str)]
        heads = [h for h in heads if len(h) >= 6 and h not in NAV_WORDS]
        if heads:
            title = max(heads, key=len)
    return title, (best.get("href") or "").strip()


def dom_path(el: Any) -> str:
    """Compact debug path, e.g. ``div#content > ul.news_list``."""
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


def _entry(
    el: Any,
    base_url: str,
    page_dom: str,
    click_links: dict[str, dict[str, Any]] | None = None,
    allow_text: bool = False,
) -> dict[str, Any] | None:
    """Build one entry, preferring a resolved click link when present.

    ``click_links`` is keyed by the exact lxml XPath of the row.  The resolver
    produces it from the browser DOM; rows without a resolved URL stay absent,
    so a click-only candidate never gets a fabricated href.
    """
    click = (click_links or {}).get(el.getroottree().getpath(el))
    link_mode = "text" if allow_text else ""
    if click and click.get("url"):
        title = clean_title(click.get("title") or norm_text(el.text_content()))
        href_abs = canonicalize_url(base_url, str(click["url"]))
        link_mode = "click"
        click_status = click.get("link_status") or "resolved"
    else:
        title, href = best_anchor(el)
        href_abs = canonicalize_url(base_url, href) if href else ""
        click_status = ""
        # A card may wrap the link around an image and put its title in a
        # sibling heading; "在线浏览"/"查看详细" is a CTA, not the row title.
        generic = ("在线浏览", "查看详细", "阅读全文", "了解更多", "详情", "more", "MORE")
        if (href_abs or allow_text) and (not title or title in generic or len(title) < 8):
            heads = [norm_text(h.text_content()) for h in el.xpath(
                ".//h1|.//h2|.//h3|.//h4")]
            if not heads:
                heads = [norm_text(h.text_content()) for h in el.xpath(
                    ".//h5|.//h6|.//span|.//p")]
            cands = [h for h in heads if len(h) >= 6 and h not in generic
                     and h not in NAV_WORDS and not DATE_RE.search(h)]
            if cands:
                title = max(cands, key=len)
    if allow_text and not href_abs:
        link_mode = "text"
    if not title or len(title) < 4 or (not href_abs and not allow_text):
        return None
    if title in NAV_WORDS or len(title) < 6:
        return None
    entry_text = norm_text(el.text_content())
    date_match = DATE_RE.search(entry_text) or DATE_RE.search(title)
    year_match = YEAR_RE.search(title + " " + entry_text)
    click_date = (click or {}).get("date") or ""
    date_value = click_date or (date_match.group(0) if date_match else "")
    return {
        "title": title[:200],
        "title_key": clean_title(title)[:200],
        "url": href_abs,
        "text": entry_text[:300],
        "date": date_value,
        "year": year_match.group(0) if year_match else "",
        "kw": bool(SCORE_RE.search(title)),
        # v3.3: an entry is any row of the main list that carries a link.  Where
        # that link points — a site page, a WeChat article, a PDF/DOC — does not
        # change whether the row is a list item, so these two URL-shape signals
        # are fixed constants and never count against a candidate.
        "detail": True,
        "external": False,
        "link_mode": link_mode,
        "link_status": click_status,
    }


def _boilerplate_score(el: Any) -> int:
    hits: list[str] = []
    hits += BOILER_RE.findall((el.get("class") or "") + " " + (el.get("id") or ""))
    for anc in el.iterancestors():
        if not isinstance(anc.tag, str):
            continue
        hits += BOILER_RE.findall(
            (anc.get("class") or "") + " " + (anc.get("id") or "") + " " + anc.tag
        )
        if anc.tag in ("header", "footer", "nav", "aside"):
            hits.append(anc.tag)
    return len(set(hits))


def _numeric_ratio(el: Any) -> tuple[float, int]:
    numeric = total = 0
    for cell in el.xpath(".//td|.//th"):
        total += 1
        if NUM_RE.match(norm_text(cell.text_content())):
            numeric += 1
    return (numeric / max(1, total), numeric)


# --- container context -------------------------------------------------------
# These are vocabularies of *layout role* words used by CMS themes, not site
# selectors.  A candidate's own class/id tokens and those of every ancestor are
# matched exactly (whole token), so "tab" never fires on "table".  They only
# become numbers the models can weigh; no token removes a candidate.
NAV_TOKENS = frozenset({
    "nav", "navbar", "navi", "navigation", "navigate", "navbox", "menu", "menus",
    "submenu", "subnav", "navmenu", "topnav", "mainnav", "headnav", "footnav",
    "dropdown", "breadcrumb", "breadcrumbs", "crumb", "crumbs", "wp_nav", "wp_menu",
})
FOOTER_TOKENS = frozenset({
    "footer", "foot", "copyright", "friendlink", "friendlinks", "friend", "flink",
    "links", "link", "bottom", "footnav",
})
WIDGET_TOKENS = frozenset({
    "sidebar", "widget", "widgets", "toolbar", "topbar", "header", "swiper",
    "carousel", "slider", "slideshow", "slide", "banner", "banners", "tabs", "tab",
    "quick", "quicknav", "quicklink", "scroller",
})
# Entry-level boilerplate vocabulary.  These describe the *role* of a row,
# not a site: a footer registration row, a placeholder "more" row, or a
# PDF/attachment row is not a content-list item.  They become ratios, never
# hard URL selectors.
LEGAL_ENTRY_RE = re.compile(
    r"ICP备|公安备|公网安备|备案|版权|copyright|教育部学生服务|联系我们|管理入口|"
    r"点击查看更多|查看更多|隐私|免责|网站地图|邮编|邮政编码|电话|地址|"
    r"学生工作部|招生办公众号", re.I,
)
PLACEHOLDER_ENTRY_RE = re.compile(r"点击查看更多|查看更多|more\s*[>»≫›]*|^更多$", re.I)
ATTACHMENT_ENTRY_RE = re.compile(r"\.pdf|\.docx?|\.xlsx?|\.zip|下载|附件|reader|阅读器", re.I)
PAGINATION_TEXT_RE = re.compile(r"下一页|上一页|下页|上页|尾页|末页|共\s*\d+\s*页|共\s*\d+\s*条|当前\s*\d+\s*/\s*\d+\s*页|第\s*\d+\s*页|pagination|page-nav|pager|pagebox")
PAGINATION_CLASS_TOKENS = frozenset({
    "page", "pages", "paging", "paginator", "pager", "pagination", "pagenav",
    "pagebox", "pagebar", "pagenum", "page_num", "page_number",
})
# Image rotators (banner, campus photo strip).  A page whose top holds one of
# these is laid out as a portal, whatever lists follow.
CAROUSEL_TOKENS = frozenset({
    "swiper", "carousel", "slider", "slideshow", "slide", "banner", "lunbo", "flexslider",
})
_CAROUSEL_HINT_RE = re.compile(r"swiper|carousel|slider|slideshow|slide|banner|lunbo", re.I)
_CAROUSEL_MIN_IMGS = 2
# “上一篇 / 下一篇” (and their variants) only occur on an article detail page;
# they are never column-list rows.
ARTICLE_NAV_RE = re.compile(r"上一篇|下一篇|上一条|下一条")
ARTICLE_META_RE = re.compile(r"发布时间|发布于|浏览次数|浏览量|查看次数|阅读次数|来源[:：]|作者[:：]|编辑[:：]|关闭窗口")
ARTICLE_HINT_RE = re.compile(r"article|content|detail|news_content|v_news|txt|post|body", re.I)
ARTICLE_BLOCK_TAGS = {"article", "main", "section", "div", "td", "p"}
# The overflow link of a *teaser* section ("更多" / "more").  A page whose own
# list it is offers a pager, not a "more" link: "more" says the block is a
# preview of a list that lives on another page.
MORE_TEXT_RE = re.compile(r"^(更多|查看更多|更多\s*[>»≫›]+|more\s*[>»≫›]*|>>|>>\s*更多|more\.?\.)$", re.I)
_MORE_SIBLINGS = 4
# Last path segment of a channel / section URL (``index.htm``, ``list.html`` …).
SECTION_LAST_RE = re.compile(r"^(index|default|list|column|channel|category|home|main)\.[a-z0-9]+$", re.I)
# A single-card container (one published item) is still a list when its
# wrapper class names a list/column; keep it for the model.
LIST_CLASS_RE = re.compile(r"list|news|item|article|zszc|column|xxgg|gglist", re.I)
# A text node at least this long is running prose, not a list-item title.
PROSE_MIN_CHARS = 60
_CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _attr_tokens(el: Any) -> set[str]:
    out: set[str] = set()
    for attr in ("class", "id"):
        for name in (el.get(attr) or "").split():
            for tok in _CAMEL_RE.sub("_", name).lower().split("_"):
                for part in re.split(r"[^a-z0-9]+", tok):
                    if part:
                        out.add(part)
    return out


def _context_tokens(el: Any, vocab: frozenset[str]) -> int:
    """Distinct vocabulary tokens on the element and all its ancestors."""
    hits: set[str] = set()
    cur = el
    while cur is not None and isinstance(cur.tag, str):
        hits |= _attr_tokens(cur) & vocab
        cur = cur.getparent()
    return len(hits)


HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
HEADING_TOKEN_RE = re.compile(r"^(title|tit|bt|heading|caption|subtitle|sub_title|head)$", re.I)
BOILER_HEADING_RE = re.compile(r"相关|推荐|热门|最新|更多|资讯|公告|动态|阅读|导航|栏目|链接|友情|热门推荐", re.I)
HIDDEN_TOKENS = frozenset({"hidden", "hide", "invisible", "sr_only", "sr-only", "d_none", "display_none"})


def _is_descendant(el: Any, ancestor: Any) -> bool:
    """True when ``el`` is inside ``ancestor`` (identity, not selector)."""
    if ancestor is None:
        return False
    cur = el
    while cur is not None and isinstance(cur.tag, str):
        if cur is ancestor:
            return True
        cur = cur.getparent()
    return False


def _ancestor_chain(el: Any) -> list[Any]:
    return [cur for cur in el.iterancestors() if isinstance(cur.tag, str)]


def _hidden_ancestor(el: Any) -> bool:
    """Inline / attribute-level hiding, a layout fact rather than a site rule."""
    cur = el
    while cur is not None and isinstance(cur.tag, str):
        if cur.get("hidden") is not None or (cur.get("aria-hidden") or "").lower() == "true":
            return True
        style = (cur.get("style") or "").replace(" ", "").lower()
        if "display:none" in style or "visibility:hidden" in style:
            return True
        if _attr_tokens(cur) & HIDDEN_TOKENS:
            return True
        cur = cur.getparent()
    return False


def _heading_context(el: Any) -> dict[str, Any]:
    """Nearest preceding heading/title sibling at the candidate or parent level."""
    cur = el
    for _ in range(4):
        if cur is None:
            break
        prev = cur.getprevious()
        while prev is not None:
            if isinstance(prev.tag, str):
                tag = prev.tag.lower()
                cls = " ".join((prev.get("class") or "").split())
                tok = _attr_tokens(prev)
                if tag in HEADING_TAGS or any(HEADING_TOKEN_RE.match(t) for t in tok):
                    txt = norm_text(prev.text_content())
                    if 0 < textlen(txt) <= 100:
                        return {"ctx_heading_len": textlen(txt),
                                "ctx_heading_boiler": 1 if BOILER_HEADING_RE.search(txt) else 0}
            prev = prev.getprevious()
        cur = cur.getparent()
    return {"ctx_heading_len": 0, "ctx_heading_boiler": 0}


def _in_landmark(el: Any) -> bool:
    cur = el
    while cur is not None and isinstance(cur.tag, str):
        if cur.tag in ("nav", "header", "footer", "aside"):
            return True
        cur = cur.getparent()
    return False


def _node_role(el: Any) -> dict[str, int | str]:
    """Semantic DOM role of a candidate container.

    This is the candidate-level signal the page-level model was missing: a
    repeated block inside ``<footer>`` or ``<nav>`` is chrome, while the same
    repeated block inside ``<main>`` / ``<article>`` is page content.  Only the
    semantic tags are used for the hard role; class tokens remain separate
    features so a genuinely content-like ``ul.nav-left`` is not discarded.
    """
    tags: set[str] = set()
    cur = el
    while cur is not None and isinstance(cur.tag, str):
        tags.add(cur.tag.lower())
        cur = cur.getparent()
    role = "generic"
    if "footer" in tags:
        role = "footer"
    elif "nav" in tags:
        role = "nav"
    elif "header" in tags:
        role = "header"
    elif "aside" in tags:
        role = "aside"
    elif "article" in tags or "main" in tags:
        role = "content"
    return {
        "anc_nav": int("nav" in tags),
        "anc_header": int("header" in tags),
        "anc_footer": int("footer" in tags),
        "anc_aside": int("aside" in tags),
        "anc_article": int("article" in tags),
        "anc_main": int("main" in tags),
        "in_content_region": int("article" in tags or "main" in tags),
        "role_nav": int(role == "nav"),
        "role_header": int(role == "header"),
        "role_footer": int(role == "footer"),
        "role_aside": int(role == "aside"),
        "role_content": int(role == "content"),
        "role_generic": int(role == "generic"),
        "node_role": role,
    }


def _entry_ratio(entries: list[dict[str, Any]], pattern: re.Pattern[str], field: str = "title") -> float:
    if not entries:
        return 0.0
    hits = 0
    for e in entries:
        value = str(e.get(field) or "")
        if field == "title" and not value:
            value = str(e.get("text") or "")
        if pattern.search(value):
            hits += 1
    return hits / len(entries)


def _main_region_stats(d: Any, page_len: int) -> dict[str, Any]:
    """Largest semantic main/article region, if the template exposes one."""
    nodes = d.xpath("//main|//article")
    if not nodes:
        return {"page_has_main": 0, "page_main_textlen": 0, "page_main_share": 0.0}
    node = max(nodes, key=lambda x: textlen(x.text_content()))
    main_len = textlen(norm_text(node.text_content()))
    return {
        "page_has_main": 1,
        "page_main_textlen": main_len,
        "page_main_share": round(main_len / max(1, page_len), 3),
    }


def is_section_url(url: str) -> bool:
    """True for URLs that point at a channel root rather than one document.

    Structural only: no digits in the path, and either a trailing slash, no
    file extension, or a conventional directory index name.
    """
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    path = parsed.path
    if re.search(r"\d", path) or parsed.query:
        return False
    if path.endswith("/"):
        return True
    last = path.rsplit("/", 1)[-1]
    if "." not in last:
        return True
    return bool(SECTION_LAST_RE.match(last))


def _prose_stats(d: Any) -> tuple[float, int]:
    """(share of page text that sits in long text nodes, long-node chars)."""
    long_chars = total = 0
    for node in d.iter():
        if not isinstance(node.tag, str) or node.tag == "a":
            continue
        txt = node.text
        if not txt:
            continue
        n = textlen(txt)
        total += n
        if n >= PROSE_MIN_CHARS:
            long_chars += n
    return (long_chars / max(1, total), long_chars)


def _parent_residual(el: Any, page_len: int) -> tuple[int, float, float]:
    """Prose-like text sitting beside a candidate inside its nearest ancestor.

    A related-article/sidebar list is embedded in an article wrapper: most of
    the wrapper text is prose outside the list itself.  A real main list has
    little such residual.  Counts only; the page model decides.
    """
    el_text = textlen(norm_text(el.text_content()))
    best = (0, 0.0, 1.0)
    for anc in list(el.iterancestors())[:6]:
        if not isinstance(anc.tag, str) or anc.tag in {"html", "body", "head"}:
            continue
        anc_text = textlen(norm_text(anc.text_content()))
        resid = anc_text - el_text
        if resid < 30:
            continue
        link_chars = sum(textlen(norm_text(a.text_content())) for a in anc.xpath(".//a"))
        el_link = sum(textlen(norm_text(a.text_content())) for a in el.xpath(".//a"))
        resid_link = max(0, link_chars - el_link)
        density = resid_link / max(1, resid)
        if density <= 0.40 and resid > best[0]:
            best = (resid, resid / max(1, page_len), density)
    return best


def _article_stats(d: Any, page_text: str, page_len: int) -> dict[str, Any]:
    """Structural signals of a single-article page.

    A detail page usually has one prose block whose text is much larger than
    its link text, an optional ``上一篇/下一篇`` strip, and often a PDF
    attachment.  These are counts, never a status decision: the page model
    learns how much each signal matters.
    """
    title = norm_text(" ".join(d.xpath("//title/text()")))
    h1s = d.xpath("//h1")
    h1_text = norm_text(" ".join(" ".join(h.itertext()) for h in h1s))
    best_chars = 0
    best_density = 1.0
    best_hint = 0
    best_tag = ""
    best_score = 0.0
    best_el = None
    best_idx = -1
    prose_chars = 0
    prose_density = 1.0
    prose_el = None
    prose_idx = -1
    for idx, el in enumerate(d.iter()):
        if not isinstance(el.tag, str) or el.tag not in ARTICLE_BLOCK_TAGS:
            continue
        if el.tag in {"body", "html", "nav", "header", "footer", "aside"}:
            continue
        cls = " ".join((el.get("class") or "", el.get("id") or ""))
        txt = norm_text(el.text_content())
        n = textlen(txt)
        if n < 120:
            continue
        link_chars = sum(textlen(norm_text(a.text_content())) for a in el.xpath(".//a"))
        density = link_chars / max(1, n)
        # Prefer prose-like blocks; a wrapper with many links loses to its
        # article child.  The result is still a raw signal, not a hard cut.
        score = n * max(0.0, 1.0 - density)
        hint = 1 if ARTICLE_HINT_RE.search(cls) else 0
        if hint:
            score *= 1.15
        if score > best_score:
            best_chars, best_density, best_hint, best_tag, best_score = n, density, hint, el.tag, score
            best_el = el
            best_idx = idx
        # A running-prose block: long text, few link characters.  Table
        # layout cells are excluded: a page-wide <td> can contain the whole
        # site's text while still being a layout wrapper, not an article body.
        if density <= 0.35 and n > prose_chars and el.tag not in {"table", "tbody", "tr", "td", "th"}:
            prose_chars = n
            prose_density = density
            prose_el = el
            prose_idx = idx
    pdf_links = 0
    attachment_links = 0
    for a in d.xpath("//a"):
        href = (a.get("href") or "").lower()
        text = norm_text(a.text_content())
        if ".pdf" in href:
            pdf_links += 1
        if "附件" in text or "下载" in text:
            attachment_links += 1
    return {
        "article_nav": bool(ARTICLE_NAV_RE.search(page_text)),
        "article_text_chars": best_chars,
        "article_text_share": round(best_chars / max(1, page_len), 3),
        "article_link_density": round(best_density, 3),
        "article_block_hint": best_hint,
        "article_block_tag": best_tag,
        "article_prose_chars": prose_chars,
        "article_prose_share": round(prose_chars / max(1, page_len), 3),
        "article_prose_density": round(prose_density, 3),
        "_article_body_el": best_el,
        "_article_body_idx": best_idx,
        "_article_prose_el": prose_el,
        "_article_prose_idx": prose_idx,
        "h1_count": len(h1s),
        "h1_len": textlen(h1_text),
        "title_len": textlen(title),
        "title_text": title[:300],
        "h1_text": h1_text[:300],
        "article_meta": 1 if ARTICLE_META_RE.search(page_text) else 0,
        "article_meta_count": len(ARTICLE_META_RE.findall(page_text)),
        "pdf_link_count": pdf_links,
        "attachment_link_count": attachment_links,
    }


def _pagination_regions(d: Any, page_len: int) -> tuple[set[int], list[Any]]:
    """Element ids of the regions that carry a pager (the pager's ancestors).

    The ids are only unique while the elements are alive, so the elements are
    returned next to the ids and the caller must keep them until the analysis
    is done (lxml hands out proxy objects on demand and reuses their addresses).
    """
    region: set[int] = set()
    alive: list[Any] = []
    for sub in d.iter():
        if not isinstance(sub.tag, str):
            continue
        has_cls = bool(_attr_tokens(sub) & PAGINATION_CLASS_TOKENS)
        # The text test is limited to small blocks: pager words live in a short
        # element, and skipping big wrappers keeps this linear in page size.
        if not has_cls and not (len(sub) <= 30 and PAGINATION_TEXT_RE.search(norm_text(sub.text_content() or ""))):
            continue
        cur = sub
        # Stop at wrappers that hold most of the page: a pager next to the body
        # tag says nothing about which block is the list.
        while cur is not None and isinstance(cur.tag, str) and id(cur) not in region:
            if textlen(cur.text_content()) > 0.85 * page_len:
                break
            region.add(id(cur))
            alive.append(cur)
            cur = cur.getparent()
    return region, alive


def _near_pagination(el: Any, region: set[int]) -> int:
    cur = el
    for _ in range(6):
        if cur is None or not isinstance(cur.tag, str):
            break
        if id(cur) in region:
            return 1
        cur = cur.getparent()
    return 0


def _near_more(el: Any) -> int:
    """1 when a "more" link sits beside the block (its own or its wrapper's siblings)."""
    levels = 0
    cur = el
    while cur is not None and isinstance(cur.tag, str) and levels < 3:
        p = cur.getparent()
        if p is None or not isinstance(p.tag, str):
            break
        sibs = [s for s in p if isinstance(s.tag, str)]
        try:
            i = sibs.index(cur)
        except ValueError:
            break
        near = sibs[i + 1:i + 1 + _MORE_SIBLINGS] + sibs[max(0, i - _MORE_SIBLINGS):i]
        for s in near:
            # Only short neighbours are section headers / footers of the block.
            if textlen(s.text_content()) > 60:
                continue
            for a in s.xpath(".//a[@href]"):
                if MORE_TEXT_RE.match(norm_text(a.text_content())):
                    return 1
        # Go up only through thin wrappers that hold this block alone.
        if len(sibs) > 1:
            break
        cur = p
        levels += 1
    return 0


def _filter_signal(d: Any, page_text: str) -> dict[str, Any]:
    selects = len(d.xpath("//select"))
    prov_labels = sum(1 for p in PROVINCES if p in page_text)
    numeric_rows = 0
    for tr in d.xpath("//tr"):
        cells = [norm_text(c.text_content()) for c in tr.xpath("./td|./th")]
        if len(cells) >= 3 and sum(1 for c in cells if NUM_RE.match(c)) >= 2:
            numeric_rows += 1
    provclick = yearclick = labels = 0
    for e in d.xpath("//a|//button|//li|//label|//span"):
        tx = norm_text(e.text_content())
        if any(tx == p or (tx.startswith(p) and len(tx) <= len(p) + 6) for p in PROVINCES):
            provclick += 1
        if re.fullmatch(r"20(?:1[5-9]|2[0-7])", tx) or re.fullmatch(
            r"20(?:1[5-9]|2[0-7])[（(]\d+[）)]", tx
        ):
            yearclick += 1
    for k in ("省份", "年份", "科类", "批次", "类型", "选科", "专业", "生源地", "录取批次"):
        if k + "：" in page_text or k + ":" in page_text:
            labels += 1
    signal = (
        selects >= 2
        or (labels >= 2 and prov_labels >= 8 and numeric_rows >= 3)
        or (numeric_rows >= 5 and (selects >= 1 or yearclick >= 2))
        or (provclick >= 8 and yearclick >= 2 and numeric_rows >= 3)
    )
    return {
        "selects": selects,
        "prov_labels": prov_labels,
        "numeric_rows": numeric_rows,
        "provclick": provclick,
        "yearclick": yearclick,
        "labels": labels,
        "filter_signal": bool(signal),
    }


def analyze_html(
    raw: str,
    base_url: str,
    max_candidates: int = 30,
    click_links: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Generate list candidates from DOM alone.

    Returns ``None`` when the page cannot be parsed.  Otherwise the dict has
    ``candidates`` (sorted by heuristic score), page-level filter signals and
    the page text length.
    """
    if not raw:
        return None
    try:
        d = LH.fromstring(raw)
    except Exception:
        return None
    for bad in d.xpath("//script|//style|//noscript"):
        parent = bad.getparent()
        if parent is not None:
            parent.remove(bad)

    page_text = norm_text(d.text_content())
    page_len = max(1, textlen(page_text))
    page_has_pager = bool(PAGINATION_TEXT_RE.search(page_text))
    main_region = _main_region_stats(d, page_len)
    total_el = max(1, len(d.xpath("//*")))
    page_links = len(d.xpath("//a[@href]"))
    page_tables = len(d.xpath("//table"))
    page_inputs = len(d.xpath("//input|//select|//textarea"))
    page_forms = len(d.xpath("//form"))
    page_imgs = len(d.xpath("//img"))
    # Page-level context shared by every candidate.
    page_dom = domain_of(base_url)
    anchor_counts: Counter[str] = Counter()
    for a in d.xpath("//a[@href]"):
        abs_url = canonicalize_url(base_url, (a.get("href") or "").strip())
        if abs_url:
            anchor_counts[abs_url] += 1
    prose_ratio, prose_chars = _prose_stats(d)
    article = _article_stats(d, page_text, page_len)
    article_nav = bool(article["article_nav"])
    article_body_el = article.pop("_article_body_el", None)
    article_prose_el = article.pop("_article_prose_el", None)
    article.pop("_article_body_idx", None)
    article.pop("_article_prose_idx", None)
    pagi_region, _pagi_alive = _pagination_regions(d, page_len)
    candidates: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    # Nesting between candidates.  Elements come in document order, so a stack
    # of (element, document index) gives every element a stable integer id and
    # its parent's id; ``owner`` then maps an element id to the candidates made
    # for it.  lxml proxy objects are created on demand, so ``id(el)`` is not a
    # safe key here.
    stack: list[tuple[Any, int]] = []
    owner: dict[int, list[int]] = {}
    parent_idx: list[list[int]] = []          # per candidate: candidates of the nearest candidate ancestor
    carousels = 0
    carousel_anc: list[bool] = []              # per stack entry: is a carousel flagged at or below it

    for idx, el in enumerate(d.iter()):
        if not isinstance(el.tag, str):
            continue
        parent = el.getparent()
        while stack and stack[-1][0] is not parent:
            stack.pop()
            carousel_anc.pop()
        inside_carousel = any(carousel_anc)
        if _CAROUSEL_HINT_RE.search((el.get("class") or "") + " " + (el.get("id") or "")) and not inside_carousel:
            if (_attr_tokens(el) & CAROUSEL_TOKENS) and len(el.xpath(".//img")) >= _CAROUSEL_MIN_IMGS:
                carousels += 1
                inside_carousel = True
        stack.append((el, idx))
        carousel_anc.append(inside_carousel)
        kids = [c for c in el if isinstance(c.tag, str)]
        if len(kids) < 2:
            # A one-row column without a pager can still be the whole list
            # (a category with exactly one published article).  Keep it when
            # the container is a real list tag or a single-card div wrapper,
            # and not page chrome; the model decides.
            single_div = (
                el.tag == "div" and len(kids) == 1 and not _in_landmark(el)
                and LIST_CLASS_RE.search((el.get("class") or "") + " " + (el.get("id") or ""))
                and isinstance(kids[0].tag, str) and kids[0].tag == "div"
                and kids[0].xpath(".//a[@href]")
            )
            if not ((el.tag in {"ul", "ol", "table", "tbody", "dl"} and len(kids) >= 1 and not _in_landmark(el)) or single_div):
                continue
        groups: dict[str, list[Any]] = {}
        for child in kids:
            groups.setdefault(node_sig(child), []).append(child)
        group_specs: list[tuple[str, list[Any], bool]] = [
            (sig, group, False) for sig, group in groups.items() if len(group) >= 2
        ]
        # A list whose item classes differ (e.g. promoted / pinned cards) would
        # otherwise be split into two tiny groups.  Add one tag-level fallback
        # group; it is a candidate, not a winner, and the ranker decides.
        by_tag: dict[str, list[Any]] = {}
        for child in kids:
            by_tag.setdefault(child.tag, []).append(child)
        if len(groups) > 1:
            for tag, group in by_tag.items():
                if len(group) >= 3:
                    group_specs.append((f"LOOSE|{tag}", group, True))
        # Card lists are frequently built as repeated <div> siblings rather
        # than ul/table rows (e.g. a grid of announcement cards).  Keep them
        # as candidates too; the ranker decides whether they are the main list.
        if el.tag in {"div", "section"} and not _in_landmark(el) and len(kids) >= 2:
            for sig, group in groups.items():
                if len(group) >= 2 and all(c.tag in {"div", "li", "article"} for c in group):
                    group_specs.append((f"CARD|{sig}", group, False))
        # A short column can have one row whose class differs from its siblings
        # (or only one row in total).  With a pager this is a genuine list
        # container; keeping it lets the model see the short-list case.
        if 1 <= len(kids) <= 3 and el.tag in {"ul", "ol", "table", "tbody", "dl"} and not _in_landmark(el):
            group_specs.append((f"SINGLE|{el.tag}", kids, False))
        # One-card containers are often a div wrapper (div.zszcdel > div.item)
        # rather than a ul/table.  Keep the single card only when the wrapper
        # class/id names a list-like block.
        if (el.tag == "div" and len(kids) == 1 and not _in_landmark(el)
                and LIST_CLASS_RE.search((el.get("class") or "") + " " + (el.get("id") or ""))
                and isinstance(kids[0].tag, str) and kids[0].tag == "div"
                and kids[0].xpath(".//a[@href]")):
            group_specs.append(("SINGLE|div", kids, False))
        for sig, group, loose in group_specs:
            key = (idx, sig)          # document index: stable, unlike id(el)
            if key in seen:
                continue
            seen.add(key)
            entries: list[dict[str, Any]] = []
            nav_count = 0
            text_only = bool(
                not el.xpath(".//a[@href]")
                and el.tag in {"ul", "ol", "dl"}
                and LIST_CLASS_RE.search((el.get("class") or "") + " " + (el.get("id") or ""))
            )
            for child in group:
                entry = _entry(child, base_url, page_dom, click_links=click_links,
                               allow_text=text_only)
                if entry is None:
                    nav_count += 1
                    continue
                entries.append(entry)
            if len(entries) < 2:
                # A one-row column with a pager is still a genuine list
                # container (the page shows one row and navigates to more).
                # Keep it as a candidate; the feature ``single_row`` lets the
                # model distinguish it from a lone link/article footer.
                if not (
                    len(entries) == 1
                    and len(group) <= 3
                    and (el.tag in {"ul", "ol", "table", "tbody", "dl"} or sig == "SINGLE|div")
                    and not _in_landmark(el)
                ):
                    continue

            n = len(entries)
            role_stats = _node_role(el)
            entry_legal_ratio = _entry_ratio(entries, LEGAL_ENTRY_RE)
            entry_placeholder_ratio = _entry_ratio(entries, PLACEHOLDER_ENTRY_RE)
            entry_attachment_ratio = _entry_ratio(entries, ATTACHMENT_ENTRY_RE, "url")
            title_lens = [len(e["title"]) for e in entries]
            title_mean = sum(title_lens) / n
            title_std = math.sqrt(sum((x - title_mean) ** 2 for x in title_lens) / n)
            date_ratio = sum(1 for e in entries if e["date"]) / n
            kw_ratio = sum(1 for e in entries if e["kw"]) / n
            year_ratio = sum(1 for e in entries if e["year"]) / n
            detail_ratio = sum(1 for e in entries if e["detail"]) / n
            ext_ratio = sum(1 for e in entries if e["external"]) / n
            uniq_ratio = len({e["url"] for e in entries}) / n
            uniq_title_ratio = len({e["title_key"] for e in entries}) / n
            nav_ratio = nav_count / max(1, nav_count + n)
            avg_len = sum(len(e["title"]) for e in entries) / n
            text_lens = [textlen(norm_text(e.get("text") or "")) for e in entries]
            entry_text_mean = sum(text_lens) / n
            entry_summary_ratio = sum(
                1 for i, x in enumerate(text_lens) if x >= 40 and x >= 1.8 * max(1, len(entries[i]["title"]))
            ) / n
            title_q = (0.4 * min(1.0, max(0.0, (avg_len - 6) / 30))
                       + 0.3 * kw_ratio + 0.3 * year_ratio)

            cls = " ".join((el.get("class") or "").split())
            eid = el.get("id") or ""
            resid_chars, resid_share, resid_density = _parent_residual(el, page_len)
            entry_text_max_share = max(text_lens) / max(1, sum(text_lens))
            title_cv = title_std / max(1.0, title_mean)
            root_cand = 1.0 if (el.tag in {"html", "body"} or sum(1 for _ in el.iterancestors()) <= 1) else 0.0
            bl_score = _boilerplate_score(el)
            share = textlen(el.text_content()) / page_len
            prior = 2 if 0.03 <= share <= 0.65 else (-2 if share > 0.8 else 0)
            numeric_ratio, numeric_cells = _numeric_ratio(el)
            num_pen = 2 if (numeric_ratio > 0.25 and numeric_cells >= 5) else 0

            heading_ctx = _heading_context(el)
            hidden_ancestor = _hidden_ancestor(el)
            in_article_body = _is_descendant(el, article_body_el)
            contains_article_body = _is_descendant(article_body_el, el)
            in_article_prose = _is_descendant(el, article_prose_el)
            contains_article_prose = _is_descendant(article_prose_el, el)
            link_text_len = sum(textlen(a.text_content()) for a in el.xpath(".//a"))
            link_density = min(1.0, link_text_len / max(1, textlen(el.text_content())))
            desc_count = len(el.xpath(".//*"))
            text_density = textlen(el.text_content()) / max(1, desc_count)
            depth = sum(1 for _ in el.iterancestors())
            child_count = len(kids)
            has_pagination = bool(
                PAGINATION_TEXT_RE.search(norm_text(el.text_content()))
                or el.xpath(".//*[contains(@class,'pagination') or contains(@class,'pager')"
                            " or contains(@class,'pagebox') or contains(@class,'pagebar')]")
            )

            heuristic = (
                3 * n + 3 * title_q + 2 * date_ratio + uniq_ratio
                + prior + 1.5 * link_density
                - 3 * nav_ratio - 7 * bl_score - 2 * num_pen
            )
            # A high-link-density block in a boilerplate container with no
            # date/score signal is usually a sidebar/friend-link strip.
            if (date_ratio + kw_ratio + year_ratio) < 0.2 and bl_score > 0:
                heuristic -= 1.5 * link_density
            template_sig = f"{el.tag}|{norm_cls(cls)}|{sig.split('|')[-1]}"
            # Container context: is this block part of the chrome (nav, footer,
            # widget strip), does it repeat links that exist elsewhere on the
            # page, does it point at channel roots, and does it sit in the
            # region that carries the pager.
            dup_ratio = sum(1 for e in entries if anchor_counts.get(e["url"], 0) > 1) / n
            section_ratio = sum(1 for e in entries if is_section_url(e["url"])) / n
            click_entries = sum(1 for e in entries if e.get("link_mode") == "click")
            link_mode = ""
            if click_entries:
                link_mode = "click" if click_entries == n else "mixed"
            # Item shape: icon tiles (image + a few characters) are portal
            # quick entries, not list rows.
            img_items = sum(1 for child in group if child.xpath(".//img"))
            short_items = sum(1 for child in group if textlen(child.text_content()) <= 12)
            anc_cands: list[int] = []
            # The stack is the root-to-el chain; walk it upwards from el's parent.
            for anc_el, anc_idx in reversed(stack[:-1]):
                if anc_idx in owner:
                    anc_cands = owner[anc_idx]
                    break
            owner.setdefault(idx, []).append(len(candidates))
            parent_idx.append(anc_cands)
            candidates.append({
                "_pre": len(candidates),
                "tag": el.tag,
                "cls": cls[:120],
                "id": eid[:60],
                "family": family_sig(el),
                "template_sig": template_sig,
                "sig": sig,
                "loose": loose,
                "el_idx": idx,
                "selector": dom_path(el),
                "n": n,
                "link_mode": link_mode,
                "link_status": "resolved" if click_entries else "",
                "click_entries": click_entries,
                "score": round(heuristic, 3),
                "heuristic_score": round(heuristic, 3),
                "date_ratio": round(date_ratio, 3),
                "kw_ratio": round(kw_ratio, 3),
                "year_ratio": round(year_ratio, 3),
                "detail_ratio": round(detail_ratio, 3),
                "ext_ratio": round(ext_ratio, 3),
                "uniq_ratio": round(uniq_ratio, 3),
                "uniq_title_ratio": round(uniq_title_ratio, 3),
                "title_len_std": round(title_std, 2),
                "nav_ratio": round(nav_ratio, 3),
                "avg_len": round(avg_len, 1),
                "bl_score": bl_score,
                "numeric_ratio": round(numeric_ratio, 3),
                "numeric_cells": numeric_cells,
                "share": round(share, 3),
                "prior": prior,
                "link_density": round(link_density, 3),
                "text_density": round(text_density, 3),
                "depth": depth,
                "child_count": child_count,
                "child_ratio": round(n / max(1, child_count), 3),
                "is_table": bool(el.tag == "table" or el.xpath(".//table")),
                "has_pagination": has_pagination,
                "ctx_landmark": int(_in_landmark(el)),
                "ctx_nav_tok": _context_tokens(el, NAV_TOKENS),
                "ctx_footer_tok": _context_tokens(el, FOOTER_TOKENS),
                "ctx_widget_tok": _context_tokens(el, WIDGET_TOKENS),
                **heading_ctx,
                "hidden_ancestor": int(hidden_ancestor),
                "in_article_body": int(in_article_body),
                "contains_article_body": int(contains_article_body),
                "in_article_prose": int(in_article_prose),
                "contains_article_prose": int(contains_article_prose),
                "single_row": int(n == 1),
                "entry_text_len_mean": round(entry_text_mean, 2),
                "entry_title_len_mean": round(title_mean, 2),
                "entry_summary_ratio": round(entry_summary_ratio, 3),
                "entry_text_max_share": round(entry_text_max_share, 3),
                "entry_title_cv": round(title_cv, 3),
                "root_cand": root_cand,
                "parent_resid_chars": resid_chars,
                "parent_resid_share": round(resid_share, 3),
                "parent_resid_density": round(resid_density, 3),
                **role_stats,
                "entry_legal_ratio": round(entry_legal_ratio, 3),
                "entry_placeholder_ratio": round(entry_placeholder_ratio, 3),
                "entry_attachment_ratio": round(entry_attachment_ratio, 3),
                "article_related": int(
                    bool(role_stats["in_content_region"])
                    and float(article.get("article_text_share") or 0.0) >= 0.25
                    and share <= 0.35
                ),
                "dup_ratio": round(dup_ratio, 3),
                "section_ratio": round(section_ratio, 3),
                "near_pagi": _near_pagination(el, pagi_region),
                "more_link": _near_more(el),
                "img_item_ratio": round(img_items / max(1, len(group)), 3),
                "short_item_ratio": round(short_items / max(1, len(group)), 3),
                "pos": round(idx / total_el, 3),
                "entries": entries[:1000],
                "samples": entries[:3],
            })

    candidates.sort(key=lambda c: c["score"], reverse=True)
    # Nearest-surviving ancestor candidate by rank (-1 = none).  ``parent_idx``
    # is indexed by creation order, so map creation index -> rank first.
    for i, c in enumerate(candidates):
        c["raw_rank"] = i
    rank_of = {c["_pre"]: i for i, c in enumerate(candidates)}
    for c in candidates:
        ranks = [rank_of[j] for j in parent_idx[c["_pre"]]]
        best = min(ranks) if ranks else -1
        c["parent_cand"] = best if 0 <= best < max_candidates else -1
        del c["_pre"]
    page = _filter_signal(d, page_text)
    return {
        "candidates": candidates[:max_candidates],
        "page_textlen": page_len,
        "page_links": page_links,
        "page_tables": page_tables,
        "page_inputs": page_inputs,
        "page_forms": page_forms,
        "page_imgs": page_imgs,
        "page_carousels": carousels,
        **main_region,
        "prose_ratio": round(prose_ratio, 3),
        "prose_chars": prose_chars,
        "article_nav": article_nav,
        **{k: v for k, v in article.items() if k != "article_nav"},
        "page_anchors": len(anchor_counts),
        "page_text": page_text[:2000],
        **page,
    }


FEATURE_NAMES_V2 = (
    "log_n", "uniq", "date", "kw", "year", "detail", "ext", "nav", "avg_len",
    "numeric", "numeric_cells", "share", "link_density", "text_density",
    "depth", "child_ratio", "is_table", "has_pagination", "pos",
    "loose", "uniq_title", "title_len_std",
    "tag_ul", "tag_table", "tag_tbody", "tag_tr", "tag_div", "tag_dd", "tag_dl",
    "tag_section", "is_li_group",
    "page_textlen_log", "page_links_log", "page_tables", "page_inputs",
    "page_forms", "page_imgs", "page_selects", "page_prov_labels",
    "page_numeric_rows", "page_provclick", "page_yearclick", "page_labels",
    "cand_count_log", "n_over_links", "n_over_text", "entry_density",
    "date_or_year", "kw_or_year", "same_domain",
    "n_rel_max", "n_rel_sum", "n_rank_pct", "date_rank_pct", "kw_rank_pct",
    "share_rank_pct", "is_max_n", "is_max_share",
    "cls_nav", "cls_menu", "cls_swiper", "cls_carousel", "cls_slider",
    "cls_banner", "cls_list", "cls_news", "cls_content", "cls_friend",
    "cls_link", "cls_search", "ext_all", "date_all", "kw_all",
    "semantic_sum", "semantic_prod", "quality_sum", "external_farm",
)


def feature_vector_v2(c: dict[str, Any], page: dict[str, Any] | None = None) -> list[float]:
    """Structural + page-context features used by the tree ranker.

    No hand-written score, rank or filter threshold is fed in: the model sees
    raw structural ratios and page counts, then learns the decision boundary.
    """
    n = float(c.get("n") or 0)
    page = page or {}
    cands = page.get("candidates") or []
    page_len = float(page.get("page_textlen") or c.get("page_textlen") or 0)
    links = float(page.get("page_links") or c.get("page_links") or 0)
    tag = (c.get("tag") or "").lower()
    is_li_group = 1.0 if c.get("sig", "").split("|")[0] == "li" else 0.0
    raw_cls = (c.get("cls") or "").lower()

    def has_cls(*words: str) -> float:
        return 1.0 if any(w in raw_cls for w in words) else 0.0

    def rank_pct(key: str) -> float:
        vals = [float(x.get(key) or 0.0) for x in cands]
        if len(vals) <= 1:
            return 0.0
        v = float(c.get(key) or 0.0)
        return sum(1 for x in vals if x > v) / len(vals)

    max_n = max([float(x.get("n") or 0.0) for x in cands] or [n]) or 1.0
    sum_n = sum(float(x.get("n") or 0.0) for x in cands) or 1.0
    max_share = max([float(x.get("share") or 0.0) for x in cands] or [float(c.get("share") or 0.0)])
    return [
        math.log1p(n),
        float(c.get("uniq_ratio", 0.0)),
        float(c.get("date_ratio", 0.0)),
        float(c.get("kw_ratio", 0.0)),
        float(c.get("year_ratio", 0.0)),
        float(c.get("detail_ratio", 0.0)),
        float(c.get("ext_ratio", 0.0)),
        float(c.get("nav_ratio", 0.0)),
        float(c.get("avg_len", 0.0)),
        float(c.get("numeric_ratio", 0.0)),
        float(c.get("numeric_cells", 0)),
        float(c.get("share", 0.0)),
        float(c.get("link_density", 0.0)),
        float(c.get("text_density", 0.0)),
        float(c.get("depth", 0.0)),
        float(c.get("child_ratio", 0.0)),
        1.0 if c.get("is_table") else 0.0,
        1.0 if c.get("has_pagination") else 0.0,
        float(c.get("pos", 0.0)),
        1.0 if c.get("loose") else 0.0,
        float(c.get("uniq_title_ratio", 0.0)),
        float(c.get("title_len_std", 0.0)),
        1.0 if tag == "ul" else 0.0,
        1.0 if tag == "table" else 0.0,
        1.0 if tag == "tbody" else 0.0,
        1.0 if tag == "tr" else 0.0,
        1.0 if tag == "div" else 0.0,
        1.0 if tag == "dd" else 0.0,
        1.0 if tag == "dl" else 0.0,
        1.0 if tag == "section" else 0.0,
        is_li_group,
        math.log1p(max(0.0, page_len)),
        math.log1p(max(0.0, links)),
        float(page.get("page_tables") or 0),
        float(page.get("page_inputs") or 0),
        float(page.get("page_forms") or 0),
        float(page.get("page_imgs") or 0),
        float(page.get("selects") or 0),
        float(page.get("prov_labels") or 0),
        float(page.get("numeric_rows") or 0),
        float(page.get("provclick") or 0),
        float(page.get("yearclick") or 0),
        float(page.get("labels") or 0),
        math.log1p(max(0.0, float(len(cands)) if cands else 0)),
        n / max(1.0, links),
        n / max(1.0, page_len),
        n / max(1.0, float(c.get("child_count") or 1)),
        max(float(c.get("date_ratio") or 0), float(c.get("year_ratio") or 0)),
        max(float(c.get("kw_ratio") or 0), float(c.get("year_ratio") or 0)),
        1.0 - float(c.get("ext_ratio") or 0.0),
        n / max(1.0, max_n),
        n / max(1.0, sum_n),
        rank_pct("n"), rank_pct("date_ratio"), rank_pct("kw_ratio"), rank_pct("share"),
        1.0 if n >= max_n else 0.0,
        1.0 if float(c.get("share") or 0.0) >= max_share else 0.0,
        has_cls("nav", "navbar", "navigation"),
        has_cls("menu", "menubox", "sub-menu", "submenu"),
        has_cls("swiper", "swiper-wrapper"),
        has_cls("carousel", "carousel-wrapper"),
        has_cls("slider", "slideshow"),
        has_cls("banner", "banners"),
        has_cls("list", "list2", "newslist", "article-list", "listcon"),
        has_cls("news", "news_list", "newslist", "article"),
        has_cls("content", "maincontent", "main-content", "content_item"),
        has_cls("friend", "friendlink", "friend-link", "links"),
        has_cls("link", "links", "friendlink"),
        has_cls("search", "sousuo", "searchbox"),
        1.0 if float(c.get("ext_ratio") or 0.0) >= 0.9 else 0.0,
        1.0 if float(c.get("date_ratio") or 0.0) >= 0.9 else 0.0,
        1.0 if float(c.get("kw_ratio") or 0.0) >= 0.9 else 0.0,
        float(c.get("date_ratio") or 0.0) + float(c.get("kw_ratio") or 0.0) + float(c.get("year_ratio") or 0.0),
        float(c.get("date_ratio") or 0.0) * float(c.get("kw_ratio") or 0.0) * float(c.get("year_ratio") or 0.0),
        float(c.get("date_ratio") or 0.0) + float(c.get("kw_ratio") or 0.0) + float(c.get("year_ratio") or 0.0) + float(c.get("detail_ratio") or 0.0),
        float(c.get("ext_ratio") or 0.0) * (1.0 - min(1.0, (float(c.get("date_ratio") or 0.0) + float(c.get("kw_ratio") or 0.0) + float(c.get("year_ratio") or 0.0)) / 3.0)),
    ]

def feature_vector(c: dict[str, Any]) -> list[float]:
    """Feature vector shared by the legacy linear ranker."""
    n = float(c.get("n") or 0)
    return [
        math.log1p(n),
        float(c.get("uniq_ratio", 0.0)),
        float(c.get("date_ratio", 0.0)),
        float(c.get("kw_ratio", 0.0)),
        float(c.get("year_ratio", 0.0)),
        float(c.get("detail_ratio", 0.0)),
        float(c.get("ext_ratio", 0.0)),
        float(c.get("nav_ratio", 0.0)),
        float(c.get("avg_len", 0.0)),
        float(c.get("bl_score", 0)),
        float(c.get("numeric_ratio", 0.0)),
        float(c.get("share", 0.0)),
        float(c.get("prior", 0.0)),
        float(c.get("link_density", 0.0)),
        float(c.get("text_density", 0.0)),
        float(c.get("depth", 0.0)),
        float(c.get("child_ratio", 0.0)),
        1.0 if c.get("is_table") else 0.0,
        1.0 if c.get("has_pagination") else 0.0,
        float(c.get("pos", 0.0)),
        float(c.get("score", c.get("heuristic_score", 0.0)) or 0.0) / 50.0,
    ]


PAGE_FEATURE_NAMES = (
    "cand_count", "page_textlen_log", "page_links_log", "page_tables",
    "page_inputs", "page_forms", "page_imgs", "selects", "prov_labels",
    "numeric_rows", "provclick", "yearclick", "labels",
    "top_n", "top_date", "top_kw", "top_year", "top_detail", "top_ext",
    "top_numeric", "top_share", "top_link_density", "top_text_density",
    "top_depth", "top_is_table", "top_loose", "top_semantic",
)


def page_status_vector(page: dict[str, Any], cands: list[dict[str, Any]] | None = None) -> list[float]:
    """Page-level features for list / manual / no-list status."""
    cands = cands if cands is not None else (page.get("candidates") or [])
    def rank_value(c: dict[str, Any]) -> tuple[float, float, float]:
        model_score = c.get("model_score")
        learned = float(model_score) if model_score is not None else float(c.get("score") or 0.0)
        return (learned, float(c.get("n") or 0.0), float(c.get("share") or 0.0))

    # Ordinary pages keep the historical share-based top feature.  A
    # click-resolved candidate is explicit evidence: the row had no href but a
    # real click produced a URL, so the page status feature must use that row
    # instead of a wide, shallow wrapper.
    if any(c.get("link_mode") == "click" for c in cands):
        top = max(cands, key=rank_value) if cands else {}
    else:
        top = max(
            cands,
            key=lambda c: (float(c.get("share") or 0.0), float(c.get("n") or 0.0)),
        ) if cands else {}

    def f(k: str, default: float = 0.0) -> float:
        try:
            return float(top.get(k) if k in top else default)
        except Exception:
            return default

    return [
        float(len(cands)),
        math.log1p(max(0.0, float(page.get("page_textlen") or 0))),
        math.log1p(max(0.0, float(page.get("page_links") or 0))),
        float(page.get("page_tables") or 0),
        float(page.get("page_inputs") or 0),
        float(page.get("page_forms") or 0),
        float(page.get("page_imgs") or 0),
        float(page.get("selects") or 0),
        float(page.get("prov_labels") or 0),
        float(page.get("numeric_rows") or 0),
        float(page.get("provclick") or 0),
        float(page.get("yearclick") or 0),
        float(page.get("labels") or 0),
        f("n"), f("date_ratio"), f("kw_ratio"), f("year_ratio"),
        f("detail_ratio"), f("ext_ratio"), f("numeric_ratio"), f("share"),
        f("link_density"), f("text_density"), f("depth"),
        1.0 if top.get("is_table") else 0.0,
        1.0 if top.get("loose") else 0.0,
        sum(float(top.get(k) or 0.0) for k in ("date_ratio", "kw_ratio", "year_ratio")),
    ]


# Page-level keys every consumer of ``analyze_html`` keeps (extractor output,
# training pool).  One list, so the two cannot drift apart.
PAGE_META_KEYS = (
    "page_textlen", "page_links", "page_tables", "page_inputs", "page_forms",
    "page_imgs", "selects", "prov_labels", "numeric_rows", "provclick",
    "yearclick", "labels", "filter_signal",
    "prose_ratio", "prose_chars", "page_anchors", "page_carousels",
    "article_nav", "article_text_chars", "article_text_share",
    "article_link_density", "article_block_hint", "article_block_tag",
    "article_prose_chars", "article_prose_share", "article_prose_density",
    "h1_count", "h1_len", "title_len", "title_text", "h1_text",
    "pdf_link_count", "attachment_link_count",
    "page_has_main", "page_main_textlen", "page_main_share",
)

# --- v3.2 feature schemas ----------------------------------------------------
# Every vector is built as a named dict first and then projected onto the
# schema, so a feature can never silently shift position.
CTX_FEATURE_NAMES = (
    "ctx_landmark", "ctx_nav_tok", "ctx_footer_tok", "ctx_widget_tok",
    "ctx_heading_len", "ctx_heading_boiler", "hidden_ancestor",
    "dup_ratio", "section_ratio", "near_pagi",
    "more_link", "img_item_ratio", "short_item_ratio",
)
ROLE_FEATURE_NAMES = (
    "anc_nav", "anc_header", "anc_footer", "anc_aside", "anc_article", "anc_main",
    "in_content_region", "role_nav", "role_header", "role_footer", "role_aside",
    "role_content", "role_generic", "entry_legal_ratio", "entry_placeholder_ratio",
    "entry_attachment_ratio", "article_related",
    "in_article_body", "contains_article_body", "in_article_prose",
    "contains_article_prose", "single_row", "entry_text_len_mean",
    "entry_title_len_mean", "entry_summary_ratio",
)
FEATURE_NAMES_V3 = tuple(FEATURE_NAMES_V2) + CTX_FEATURE_NAMES + ROLE_FEATURE_NAMES + (
    "bl_score", "prose_ratio", "page_anchors_log", "share_over_max",
    "page_article_text_share", "page_article_block_hint", "page_h1_count",
    "page_title_len_log", "page_pdf_links_log", "page_article_nav",
    "page_main_share", "page_has_main", "page_main_textlen_log",
    "parent_resid_chars_log", "parent_resid_share", "parent_resid_density",
    "entry_text_max_share", "entry_title_cv", "root_cand",
)


def candidate_features(c: dict[str, Any], page: dict[str, Any] | None = None) -> dict[str, float]:
    """Named structural features of one candidate (ranker v3.2 input)."""
    page = page or {}
    vals = dict(zip(FEATURE_NAMES_V2, feature_vector_v2(c, page)))
    cands = page.get("candidates") or []
    max_share = max([float(x.get("share") or 0.0) for x in cands] or [float(c.get("share") or 0.0)]) or 1.0
    vals.update({
        "ctx_landmark": float(c.get("ctx_landmark") or 0),
        "ctx_nav_tok": float(c.get("ctx_nav_tok") or 0),
        "ctx_footer_tok": float(c.get("ctx_footer_tok") or 0),
        "ctx_widget_tok": float(c.get("ctx_widget_tok") or 0),
        "ctx_heading_len": float(c.get("ctx_heading_len") or 0),
        "ctx_heading_boiler": float(c.get("ctx_heading_boiler") or 0),
        "hidden_ancestor": float(c.get("hidden_ancestor") or 0),
        "dup_ratio": float(c.get("dup_ratio") or 0.0),
        "section_ratio": float(c.get("section_ratio") or 0.0),
        "near_pagi": float(c.get("near_pagi") or 0),
        "more_link": float(c.get("more_link") or 0),
        "img_item_ratio": float(c.get("img_item_ratio") or 0.0),
        "short_item_ratio": float(c.get("short_item_ratio") or 0.0),
        "bl_score": float(c.get("bl_score") or 0),
        "prose_ratio": float(page.get("prose_ratio") or 0.0),
        "page_anchors_log": math.log1p(max(0.0, float(page.get("page_anchors") or 0))),
        "share_over_max": float(c.get("share") or 0.0) / max_share,
        "page_article_text_share": float(page.get("article_text_share") or 0.0),
        "page_article_block_hint": float(page.get("article_block_hint") or 0.0),
        "page_h1_count": float(page.get("h1_count") or 0),
        "page_title_len_log": math.log1p(max(0.0, float(page.get("title_len") or 0))),
        "page_pdf_links_log": math.log1p(max(0.0, float(page.get("pdf_link_count") or 0))),
        "page_article_nav": 1.0 if page.get("article_nav") else 0.0,
        "page_main_share": float(page.get("page_main_share") or 0.0),
        "page_has_main": float(page.get("page_has_main") or 0.0),
        "page_main_textlen_log": math.log1p(max(0.0, float(page.get("page_main_textlen") or 0))),
        "parent_resid_chars_log": math.log1p(max(0.0, float(c.get("parent_resid_chars") or 0))),
        "parent_resid_share": float(c.get("parent_resid_share") or 0.0),
        "parent_resid_density": float(c.get("parent_resid_density") or 0.0),
        "entry_text_max_share": float(c.get("entry_text_max_share") or 0.0),
        "entry_title_cv": float(c.get("entry_title_cv") or 0.0),
        "root_cand": float(c.get("root_cand") or 0.0),
        "anc_nav": float(c.get("anc_nav") or 0),
        "anc_header": float(c.get("anc_header") or 0),
        "anc_footer": float(c.get("anc_footer") or 0),
        "anc_aside": float(c.get("anc_aside") or 0),
        "anc_article": float(c.get("anc_article") or 0),
        "anc_main": float(c.get("anc_main") or 0),
        "in_content_region": float(c.get("in_content_region") or 0),
        "role_nav": float(c.get("role_nav") or 0),
        "role_header": float(c.get("role_header") or 0),
        "role_footer": float(c.get("role_footer") or 0),
        "role_aside": float(c.get("role_aside") or 0),
        "role_content": float(c.get("role_content") or 0),
        "role_generic": float(c.get("role_generic") or 0),
        "entry_legal_ratio": float(c.get("entry_legal_ratio") or 0.0),
        "entry_placeholder_ratio": float(c.get("entry_placeholder_ratio") or 0.0),
        "entry_attachment_ratio": float(c.get("entry_attachment_ratio") or 0.0),
        "article_related": float(c.get("article_related") or 0),
        "in_article_body": float(c.get("in_article_body") or 0),
        "contains_article_body": float(c.get("contains_article_body") or 0),
        "in_article_prose": float(c.get("in_article_prose") or 0),
        "contains_article_prose": float(c.get("contains_article_prose") or 0),
        "single_row": float(c.get("single_row") or 0),
        "entry_text_len_mean": float(c.get("entry_text_len_mean") or 0.0),
        "entry_title_len_mean": float(c.get("entry_title_len_mean") or 0.0),
        "entry_summary_ratio": float(c.get("entry_summary_ratio") or 0.0),
    })
    return vals


def feature_vector_v3(c: dict[str, Any], page: dict[str, Any] | None = None) -> list[float]:
    vals = candidate_features(c, page)
    return [vals[k] for k in FEATURE_NAMES_V3]


def _top_by_share(cands: list[dict[str, Any]]) -> dict[str, Any]:
    return max(cands, key=lambda c: (float(c.get("share") or 0.0), float(c.get("n") or 0))) if cands else {}


_R_TOP_KEYS = (
    ("model_score", "model_score"), ("n", "n"), ("share", "share"), ("avg_len", "avg_len"),
    ("date_ratio", "date"), ("kw_ratio", "kw"), ("year_ratio", "year"), ("detail_ratio", "detail"),
    ("ctx_landmark", "ctx_landmark"), ("ctx_nav_tok", "ctx_nav_tok"), ("ctx_footer_tok", "ctx_footer_tok"),
    ("ctx_widget_tok", "ctx_widget_tok"), ("dup_ratio", "dup"), ("section_ratio", "section"),
    ("near_pagi", "near_pagi"), ("bl_score", "bl"), ("has_pagination", "has_pagi"), ("pos", "pos"),
    ("is_table", "is_table"), ("numeric_ratio", "numeric"), ("link_density", "link_density"),
    ("more_link", "more"), ("img_item_ratio", "img"),
    ("anc_nav", "anc_nav"), ("anc_header", "anc_header"), ("anc_footer", "anc_footer"),
    ("anc_aside", "anc_aside"), ("anc_article", "anc_article"), ("anc_main", "anc_main"),
    ("in_content_region", "in_content"), ("article_related", "article_related"),
    ("entry_legal_ratio", "legal"), ("entry_placeholder_ratio", "placeholder"),
    ("entry_attachment_ratio", "attachment"), ("role_nav", "role_nav"),
    ("role_header", "role_header"), ("role_footer", "role_footer"),
    ("role_aside", "role_aside"), ("role_content", "role_content"),
    ("in_article_body", "in_article_body"), ("contains_article_body", "contains_article_body"),
    ("in_article_prose", "in_article_prose"), ("contains_article_prose", "contains_article_prose"),
    ("single_row", "single_row"), ("ctx_heading_boiler", "heading_boiler"),
    ("hidden_ancestor", "hidden"),
    ("entry_text_max_share", "entry_max_share"), ("entry_title_cv", "entry_title_cv"),
    ("root_cand", "root_cand"), ("parent_resid_share", "parent_resid_share"),
    ("parent_resid_density", "parent_resid_density"),
)
_S_TOP_KEYS = (
    ("model_score", "model_score"), ("avg_len", "avg_len"), ("ctx_nav_tok", "ctx_nav_tok"),
    ("ctx_footer_tok", "ctx_footer_tok"), ("dup_ratio", "dup"), ("section_ratio", "section"),
    ("near_pagi", "near_pagi"),
)

# --- block layout --------------------------------------------------------------
# How the page's list blocks are arranged around the one the ranker chose.
# "Parallel" blocks are the outermost-per-branch list blocks: from every nesting
# chain only the block with the most items is kept, so a wrapper and the list
# inside it count once.  A list page has one dominant block, usually next to its
# pager; a portal page repeats several blocks of similar weight, often from one
# template, each next to its "more" link.  These are page-level facts, never a
# per-candidate verdict.
PAR_MIN_N = 3
PAR_MIN_SHARE = 0.01
PAR_SECOND_CAP = 5.0
LAYOUT_FEATURE_NAMES = (
    "par_blocks", "par_big", "par_dated", "par_dominance", "par_second_ratio",
    "par_same_tpl", "par_hhi", "par_icon", "par_pagi", "par_more", "top_in_par",
    "page_carousels",
)


def _is_friend_links(c: dict[str, Any]) -> bool:
    """External, undated, short-titled strip (friend links, cert badges)."""
    return (float(c.get("ext_ratio") or 0) >= 0.9 and float(c.get("date_ratio") or 0) < 0.5
            and float(c.get("avg_len") or 0) <= 10)


def _is_content_block(c: dict[str, Any]) -> bool:
    """A list block that carries content: dated rows, or keyword rows with real
    titles, or long-titled rows.

    The test is by shape only.  Container names are not used here: a dated
    article list often sits in an element whose class contains "nav" or
    "menu" (template naming), and dropping it would make a list page look like
    it had no content blocks at all.  Nav menus, quick-entry tiles and friend
    links fall out because they are short and undated.
    """
    if float(c.get("n") or 0) < PAR_MIN_N or float(c.get("share") or 0) < PAR_MIN_SHARE:
        return False
    if _is_friend_links(c) or float(c.get("nav_ratio") or 0) > 0.5:
        return False
    dated = float(c.get("date_ratio") or 0) >= 0.5
    kw = float(c.get("kw_ratio") or 0) >= 0.5
    avg_len = float(c.get("avg_len") or 0)
    return dated or (kw and avg_len >= 10) or avg_len >= 14


def _is_chrome(c: dict[str, Any]) -> bool:
    """Block in a landmark or under footer-ish names (used for icon tiles only)."""
    return bool(c.get("ctx_landmark") or float(c.get("ctx_footer_tok") or 0) >= 2)


def _encloses(a: dict[str, Any], b: dict[str, Any], by_rank: dict[Any, dict[str, Any]]) -> bool:
    """True when candidate ``a`` is the same block as, or wraps, candidate ``b``."""
    if a.get("el_idx") is not None and a.get("el_idx") == b.get("el_idx"):
        return True
    p = b.get("parent_cand")
    for _ in range(64):
        if p is None or not isinstance(p, int) or p < 0:
            return False
        if p == a.get("raw_rank"):
            return True
        nxt = by_rank.get(p)
        p = nxt.get("parent_cand") if nxt else None
    return False


def parallel_blocks(cands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Content blocks that do not wrap one another, most items first."""
    by_rank = {c.get("raw_rank"): c for c in cands}
    kept: list[dict[str, Any]] = []
    for c in sorted(cands, key=lambda x: -float(x.get("n") or 0)):
        if any(_encloses(k, c, by_rank) or _encloses(c, k, by_rank) for k in kept):
            continue
        kept.append(c)
    return kept


def _layout(cands: list[dict[str, Any]], rtop: dict[str, Any], carousels: Any) -> dict[str, float]:
    parallel = parallel_blocks(cands)
    blocks = [c for c in parallel if _is_content_block(c)]
    out = dict.fromkeys(LAYOUT_FEATURE_NAMES, 0.0)
    out["page_carousels"] = float(carousels or 0)
    out["par_blocks"] = float(len(blocks))
    # Icon tiles (image + a few characters) are portal quick entries; counted
    # over all parallel blocks because they never pass the content test.
    out["par_icon"] = float(sum(
        1 for c in parallel
        if not _is_chrome(c) and float(c.get("n") or 0) >= PAR_MIN_N
        and float(c.get("share") or 0) >= PAR_MIN_SHARE
        and float(c.get("img_item_ratio") or 0) >= 0.6 and float(c.get("short_item_ratio") or 0) >= 0.6
    ))
    if not blocks:
        return out
    by_rank = {c.get("raw_rank"): c for c in cands}
    chosen = rtop if rtop in blocks else None
    if chosen is None:
        # The ranker's block may sit inside a kept block, wrap a smaller one, or
        # be too small to count as content.
        chosen = next((b for b in blocks if _encloses(b, rtop, by_rank)), None) \
            or next((b for b in blocks if _encloses(rtop, b, by_rank)), None)
    shares = [float(b.get("share") or 0.0) for b in blocks]
    total = sum(shares) or 1.0

    def has_signal(b: dict[str, Any], key: str) -> bool:
        return float(b.get(key) or 0.0) >= 0.5

    out["par_big"] = float(sum(1 for b in blocks if float(b.get("n") or 0) >= 5))
    out["par_dated"] = float(sum(1 for b in blocks if has_signal(b, "date_ratio")))
    out["par_pagi"] = float(sum(1 for b in blocks if b.get("near_pagi") or b.get("has_pagination")))
    out["par_more"] = float(sum(1 for b in blocks if b.get("more_link")))
    out["par_hhi"] = sum((s / total) ** 2 for s in shares)
    out["top_in_par"] = 1.0 if chosen is rtop else 0.0
    if chosen is not None:
        mine = float(chosen.get("share") or 0.0)
        others = [s for b, s in zip(blocks, shares) if b is not chosen]
        out["par_dominance"] = mine / total
        out["par_second_ratio"] = min(PAR_SECOND_CAP, mine / max(others)) if others else PAR_SECOND_CAP
        tpl = chosen.get("template_sig")
        out["par_same_tpl"] = float(sum(1 for b in blocks if b is not chosen and b.get("template_sig") == tpl))
    return out


PAGE_FEATURE_NAMES_V3 = tuple(PAGE_FEATURE_NAMES) + tuple(f"r_{name}" for _, name in _R_TOP_KEYS) \
    + tuple(f"s_{name}" for _, name in _S_TOP_KEYS) + (
        "s_is_rank_top", "prose_ratio", "prose_chars_log", "page_anchors_log",
        "max_share", "n_share15", "n_ge5",
        "score_gap", "top_score_x_share",
        "article_text_chars_log", "article_text_share", "article_link_density",
        "article_block_hint", "h1_count", "h1_len_log", "title_len_log",
        "article_prose_chars_log", "article_prose_share", "article_prose_density",
        "article_prose_x_top_inv", "article_text_x_top_inv",
        "n_single_row", "max_single_row_share", "n_short", "short_max_score",
        "short_max_n", "short_max_share", "short_max_date", "short_max_detail",
        "short_max_kw", "short_max_text", "short_max_single", "short_max_heading",
        "heur_max_score", "heur_max_n", "heur_max_date", "heur_max_detail",
        "heur_max_kw", "heur_max_share", "heur_max_text", "heur_max_related",
        "heur_max_nav", "heur_max_heading",
        "title_year", "title_article_like", "h1_article_like",
        "single_row_signal", "single_row_signal_count", "single_row_signal_text",
        "n_strong", "top_second_ratio", "top_dup_count", "top_dup_share",
        "url_info_path", "url_sysnd_path", "url_article_path",
        "pdf_links_log", "attachment_links_log", "article_nav",
        "page_main_share", "page_has_main", "page_main_textlen_log",
        "article_meta", "article_meta_count", "parent_resid_chars_log",
    ) + LAYOUT_FEATURE_NAMES


# Semantic hint input: the page view plus the ranker's top candidate.
SEMANTIC_FEATURE_NAMES_V3 = tuple(PAGE_FEATURE_NAMES_V3) + tuple(FEATURE_NAMES_V3)


def _single_row_page_summary(cands: list[dict[str, Any]]) -> dict[str, float]:
    """One-row list signal (date + detail + not related/nav/footer)."""
    sig = [c for c in cands if c.get("single_row")
           and float(c.get("date_ratio") or 0.0) >= 0.8
           and float(c.get("detail_ratio") or 0.0) >= 0.8
           and not c.get("article_related")
           and not c.get("ctx_nav_tok")
           and not c.get("in_article_prose")
           and not c.get("ctx_heading_boiler")]
    top = max(sig, key=lambda c: float(c.get("score") or 0.0)) if sig else {}
    return {
        "single_row_signal": 1.0 if sig else 0.0,
        "single_row_signal_count": float(len(sig)),
        "single_row_signal_text": float(top.get("entry_text_len_mean") or 0.0),
    }


def _title_page_summary(analysis: dict[str, Any]) -> dict[str, float]:
    """Title-shape signals.

    A year-bearing article headline is common on an article page and also on
    a section page whose own headline names a year.  The page model uses it
    together with body/list evidence; it is not a standalone exclusion.
    """
    title = str(analysis.get("title_text") or "")
    h1 = str(analysis.get("h1_text") or "")
    year = bool(re.search(r"(?:19|20)\d{2}", title))
    article = bool(re.search(r"(?:19|20)\d{2}.{0,20}(?:招生|录取|简章|章程|通知|公告|计划|政策)", title))
    h1_article = bool(re.search(r"(?:19|20)\d{2}.{0,20}(?:招生|录取|简章|章程|通知|公告|计划|政策)", h1))
    return {
        "title_year": float(year),
        "title_article_like": float(article),
        "h1_article_like": float(h1_article),
    }


def _heur_page_summary(cands: list[dict[str, Any]]) -> dict[str, float]:
    """Best heuristic (non-ML) candidate on the page.

    Kept separately from the model-ranked top candidate so a two-row section
    list is not erased by a high-scoring navigation/footer block.
    """
    def sc(c: dict[str, Any]) -> tuple[float, float]:
        return (float(c.get("score") or 0.0), float(c.get("share") or 0.0))
    top = max(cands, key=sc) if cands else {}
    return {
        "heur_max_score": float(top.get("score") or 0.0),
        "heur_max_n": float(top.get("n") or 0.0),
        "heur_max_date": float(top.get("date_ratio") or 0.0),
        "heur_max_detail": float(top.get("detail_ratio") or 0.0),
        "heur_max_kw": float(top.get("kw_ratio") or 0.0),
        "heur_max_share": float(top.get("share") or 0.0),
        "heur_max_text": float(top.get("entry_text_len_mean") or 0.0),
        "heur_max_related": float(top.get("article_related") or 0.0),
        "heur_max_nav": float(top.get("ctx_nav_tok") or 0.0),
        "heur_max_heading": float(top.get("ctx_heading_boiler") or 0.0),
    }


def _short_page_summary(cands: list[dict[str, Any]]) -> dict[str, float]:
    """Summary of the shortest list-like containers (1-3 rows).

    This is a view over candidates, not a rule: the page model learns whether
    a one/two-row column is a real section list or a related-articles strip.
    """
    short = [c for c in cands if 0 < float(c.get("n") or 0) <= 3]
    if not short:
        return {
            "short_max_score": 0.0, "short_max_n": 0.0, "short_max_share": 0.0,
            "short_max_date": 0.0, "short_max_detail": 0.0, "short_max_kw": 0.0,
            "short_max_text": 0.0, "short_max_single": 0.0, "short_max_heading": 0.0,
        }
    def score(c: dict[str, Any]) -> tuple[float, float, float]:
        v = c.get("model_score")
        return (float(v) if v is not None else float(c.get("score") or 0.0),
                float(c.get("n") or 0.0), float(c.get("share") or 0.0))
    top = max(short, key=score)
    return {
        "short_max_score": score(top)[0],
        "short_max_n": float(top.get("n") or 0.0),
        "short_max_share": float(top.get("share") or 0.0),
        "short_max_date": float(top.get("date_ratio") or 0.0),
        "short_max_detail": float(top.get("detail_ratio") or 0.0),
        "short_max_kw": float(top.get("kw_ratio") or 0.0),
        "short_max_text": float(top.get("entry_text_len_mean") or 0.0),
        "short_max_single": float(top.get("single_row") or 0.0),
        "short_max_heading": float(top.get("ctx_heading_boiler") or 0.0),
    }


def page_features(analysis: dict[str, Any], ranked: list[dict[str, Any]] | None = None) -> dict[str, float]:
    """Named page-level features for the list / no-list decision.

    Three views of the same page: the ranker's top candidate (``r_*``), the
    widest candidate (``s_*``), page aggregates and the block layout (``par_*``:
    how many list blocks sit beside the chosen one and how much of the list
    text it holds).  The ranker score is an input here, so the page model is
    trained on out-of-fold scores (see ``train_models.py``), which is what it
    sees at run time on a new page.  URL shape is deliberately not used.
    """
    cands = analysis.get("candidates") or []
    ranked = ranked if ranked is not None else cands
    rtop = ranked[0] if ranked else {}
    stop = _top_by_share(cands)

    def g(c: dict[str, Any], key: str) -> float:
        try:
            return 1.0 if c.get(key) is True else (0.0 if c.get(key) is False else float(c.get(key) or 0.0))
        except (TypeError, ValueError):
            return 0.0

    vals: dict[str, float] = dict(zip(PAGE_FEATURE_NAMES, page_status_vector(analysis, cands)))
    for key, name in _R_TOP_KEYS:
        vals[f"r_{name}"] = g(rtop, key)
    vals["r_n"] = math.log1p(g(rtop, "n"))
    for key, name in _S_TOP_KEYS:
        vals[f"s_{name}"] = g(stop, key)
    shares = [float(c.get("share") or 0.0) for c in cands]
    second = g(ranked[1], "model_score") if len(ranked) > 1 else 0.0
    vals.update({
        "s_is_rank_top": 1.0 if rtop is stop else 0.0,
        "n_strong": float(sum(1 for c in cands if float(c.get("score") or 0.0) >= 15)),
        "top_second_ratio": (g(rtop, "score") / max(1.0, g(ranked[1], "score") if len(ranked) > 1 else 0.0)),
        "top_dup_count": float(sum(1 for c in cands if c.get("selector") == rtop.get("selector"))),
        "top_dup_share": float(sum(1 for c in cands if c.get("selector") == rtop.get("selector"))) / max(1, len(cands)),
        "prose_ratio": float(analysis.get("prose_ratio") or 0.0),
        "prose_chars_log": math.log1p(max(0.0, float(analysis.get("prose_chars") or 0))),
        "page_anchors_log": math.log1p(max(0.0, float(analysis.get("page_anchors") or 0))),
        "max_share": max(shares or [0.0]),
        "n_share15": float(sum(1 for x in shares if x >= 0.15)),
        "n_ge5": float(sum(1 for c in cands if float(c.get("n") or 0) >= 5)),
        "score_gap": g(rtop, "model_score") - second,
        "top_score_x_share": g(rtop, "model_score") * g(rtop, "share"),
        "article_text_chars_log": math.log1p(max(0.0, float(analysis.get("article_text_chars") or 0))),
        "article_text_share": float(analysis.get("article_text_share") or 0.0),
        "article_link_density": float(analysis.get("article_link_density") or 1.0),
        "article_block_hint": float(analysis.get("article_block_hint") or 0.0),
        "article_prose_chars_log": math.log1p(max(0.0, float(analysis.get("article_prose_chars") or 0))),
        "article_prose_share": float(analysis.get("article_prose_share") or 0.0),
        "article_prose_density": float(analysis.get("article_prose_density") or 0.0),
        "article_prose_x_top_inv": float(analysis.get("article_prose_share") or 0.0) * (1.0 - min(1.0, g(rtop, "share"))),
        "article_text_x_top_inv": float(analysis.get("article_text_share") or 0.0) * (1.0 - min(1.0, g(rtop, "share"))),
        "n_single_row": float(sum(1 for c in cands if c.get("single_row"))),
        "max_single_row_share": max([float(c.get("share") or 0.0) for c in cands if c.get("single_row")] or [0.0]),
        "n_short": float(sum(1 for c in cands if 0 < float(c.get("n") or 0) <= 3)),
        **_short_page_summary(cands),
        **_heur_page_summary(cands),
        **_title_page_summary(analysis),
        **_single_row_page_summary(cands),
        "h1_count": float(analysis.get("h1_count") or 0),
        "h1_len_log": math.log1p(max(0.0, float(analysis.get("h1_len") or 0))),
        "title_len_log": math.log1p(max(0.0, float(analysis.get("title_len") or 0))),
        "pdf_links_log": math.log1p(max(0.0, float(analysis.get("pdf_link_count") or 0))),
        "attachment_links_log": math.log1p(max(0.0, float(analysis.get("attachment_link_count") or 0))),
        "article_nav": 1.0 if analysis.get("article_nav") else 0.0,
        "page_main_share": float(analysis.get("page_main_share") or 0.0),
        "page_has_main": float(analysis.get("page_has_main") or 0.0),
        "page_main_textlen_log": math.log1p(max(0.0, float(analysis.get("page_main_textlen") or 0))),
        "article_meta": float(analysis.get("article_meta") or 0.0),
        "article_meta_count": float(analysis.get("article_meta_count") or 0.0),
        "parent_resid_chars_log": math.log1p(max(0.0, g(rtop, "parent_resid_chars"))),
        "url_info_path": 1.0 if "/info/" in str(analysis.get("page_url") or "") else 0.0,
        "url_sysnd_path": 1.0 if "/sys-nd/" in str(analysis.get("page_url") or "") else 0.0,
        "url_article_path": 1.0 if any(x in str(analysis.get("page_url") or "") for x in ("/info/", "/sys-nd/", "/article/", "/detail/")) else 0.0,
    })
    vals.update(_layout(cands, rtop, analysis.get("page_carousels")))
    return vals


def page_vector_v3(analysis: dict[str, Any], ranked: list[dict[str, Any]] | None = None) -> list[float]:
    vals = page_features(analysis, ranked)
    return [vals[k] for k in PAGE_FEATURE_NAMES_V3]


def check_feature_schema() -> None:
    """Fail loudly if a schema and its builder disagree (used by tests)."""
    c = {"n": 2, "tag": "ul", "cls": "x", "sig": "li|a", "entries": []}
    page = {"candidates": [c], "page_textlen": 100}
    cvec = feature_vector_v3(c, page)
    assert len(cvec) == len(FEATURE_NAMES_V3), (len(cvec), len(FEATURE_NAMES_V3))
    pvec = page_vector_v3({**page, "candidates": [c]})
    assert len(pvec) == len(PAGE_FEATURE_NAMES_V3), (len(pvec), len(PAGE_FEATURE_NAMES_V3))


def candidate_key(c: dict[str, Any]) -> tuple[Any, ...]:
    """Identity used to align a stored main candidate with its candidate list."""
    score = c.get("score", c.get("heuristic_score", 0))
    return (
        c.get("tag"),
        c.get("id"),
        c.get("cls"),
        c.get("n"),
        round(float(score or 0), 2),
    )
