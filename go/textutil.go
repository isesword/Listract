package listextract

import (
	"net/url"
	"regexp"
	"sort"
	"strings"
	"unicode"
)

var (
	dateRE            = regexp.MustCompile(`20(?:1[5-9]|2[0-7])[-/.年]\s?\d{1,2}(?:[-/.月]\s?\d{0,2})?`)
	yearRE            = regexp.MustCompile(`20(?:1[5-9]|2[0-7])`)
	scoreRE           = regexp.MustCompile(`录取|分数|投档|最低|最高|位次|分数线|招生计划|控制线|计划数|省控线`)
	detailRE          = regexp.MustCompile(`(/info/|/article/|/content/|/detail/|/news/|/202\d/|page\.htm|\.shtml|\.html|id=|aid=)`)
	numRE             = regexp.MustCompile(`^\d{1,6}(?:\.\d+)?$`)
	boilerRE          = regexp.MustCompile(`(header|footer|nav|menu|sidebar|side|breadcrumb|crumbs?|copyright|friend|link|recommend|hot|banner|search|pagination|topbar|toolbar|quick|quicklink|subnav|submenu)`)
	leadingDateRE     = regexp.MustCompile(`^\s*[\[\(【]?\s*(?:20\d{2}[-/.年]\s*\d{1,2}(?:[-/.月]\s*\d{1,2})?|\d{1,2}\s+20\d{2}[-/.年]\d{1,2})\s*[\]\)】]?\s*`)
	titleDateTailRE   = regexp.MustCompile(`\s*[\(（\[]?\s*20(?:1[5-9]|2[0-7])[-/.年]\s*\d{1,2}(?:[-/.月]\s*\d{1,2})?\s*[\)）\]]?\s*$`)
	titleTimeTailRE   = regexp.MustCompile(`\s+\d{1,2}:\d{2}(?::\d{2})?\s*$`)
	articleNavRE      = regexp.MustCompile(`上一篇|下一篇|上一条|下一条`)
	articleMetaRE     = regexp.MustCompile(`发布时间|发布于|浏览次数|浏览量|查看次数|阅读次数|来源[:：]|作者[:：]|编辑[:：]|关闭窗口`)
	articleHintRE     = regexp.MustCompile(`(?i)article|content|detail|news_content|v_news|txt|post|body`)
	headingTokenRE    = regexp.MustCompile(`(?i)^(title|tit|bt|heading|caption|subtitle|sub_title|head)$`)
	boilerHeadingRE   = regexp.MustCompile(`相关|推荐|热门|最新|更多|资讯|公告|动态|阅读|导航|栏目|链接|友情|热门推荐`)
	moreTextRE        = regexp.MustCompile(`(?i)^(更多|查看更多|更多\s*[>»≫›]+|more\s*[>»≫›]*|>>|>>\s*更多|more\.?\.)$`)
	sectionLastRE     = regexp.MustCompile(`(?i)^(index|default|list|column|channel|category|home|main)\.[a-z0-9]+$`)
	listClassRE       = regexp.MustCompile(`(?i)list|news|item|article|zszc|column|xxgg|gglist`)
	legalEntryRE      = regexp.MustCompile(`(?i)ICP备|公安备|公网安备|备案|版权|copyright|教育部学生服务|联系我们|管理入口|点击查看更多|查看更多|隐私|免责|网站地图|邮编|邮政编码|电话|地址|学生工作部|招生办公众号`)
	placeholderRE     = regexp.MustCompile(`(?i)点击查看更多|查看更多|more\s*[>»≫›]*|^更多$`)
	attachmentEntryRE = regexp.MustCompile(`(?i)\.pdf|\.docx?|\.xlsx?|\.zip|下载|附件|reader|阅读器`)
	paginationTextRE  = regexp.MustCompile(`下一页|上一页|下页|上页|尾页|末页|共\s*\d+\s*页|共\s*\d+\s*条|当前\s*\d+\s*/\s*\d+\s*页|第\s*\d+\s*页|pagination|page-nav|pager|pagebox`)
	carouselHintRE    = regexp.MustCompile(`(?i)swiper|carousel|slider|slideshow|slide|banner|lunbo`)
	titleArticleRE    = regexp.MustCompile(`(?:19|20)\d{2}.{0,20}(?:招生|录取|简章|章程|通知|公告|计划|政策)`)
	titleYearRE       = regexp.MustCompile(`(?:19|20)\d{2}`)
	yearClickRE       = regexp.MustCompile(`^(?:20(?:1[5-9]|2[0-7])|20(?:1[5-9]|2[0-7])[（(]\d+[）)])$`)
)

var navWords = setOf("首页", "学校首页", "招生首页", "招生信息", "招生信息网", "本科招生网", "通知公告", "招生动态", "报考指南", "专业介绍", "联系我们", "更多", "详情", "查看", "下一页", "上一页", "尾页", "返回", "搜索", "登录")

var trackingParams = setOf("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "from", "spm", "share_token", "share", "timestamp", "_t", "tdsourcetag")

var provinces = []string{"北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江", "上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州", "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆"}

var navTokens = setOf("nav", "navbar", "navi", "navigation", "navigate", "navbox", "menu", "menus", "submenu", "subnav", "navmenu", "topnav", "mainnav", "headnav", "footnav", "dropdown", "breadcrumb", "breadcrumbs", "crumb", "crumbs", "wp_nav", "wp_menu")
var footerTokens = setOf("footer", "foot", "copyright", "friendlink", "friendlinks", "friend", "flink", "links", "link", "bottom", "footnav")
var widgetTokens = setOf("sidebar", "widget", "widgets", "toolbar", "topbar", "header", "swiper", "carousel", "slider", "slideshow", "slide", "banner", "banners", "tabs", "tab", "quick", "quicknav", "quicklink", "scroller")
var carouselTokens = setOf("swiper", "carousel", "slider", "slideshow", "slide", "banner", "lunbo", "flexslider")
var paginationClassTokens = setOf("page", "pages", "paging", "paginator", "pager", "pagination", "pagenav", "pagebox", "pagebar", "pagenum", "page_num", "page_number")
var hiddenTokens = setOf("hidden", "hide", "invisible", "sr_only", "sr-only", "d_none", "display_none")
var headingTags = setOf("h1", "h2", "h3", "h4", "h5", "h6")
var articleBlockTags = setOf("article", "main", "section", "div", "td", "p")

func setOf(xs ...string) map[string]bool {
	m := make(map[string]bool, len(xs))
	for _, x := range xs {
		m[x] = true
	}
	return m
}

func normCls(s string) string {
	tokens := strings.Fields(strings.ToLower(s))
	keep := map[string]bool{}
	for _, token := range tokens {
		base := strings.TrimRight(token, "0123456789")
		if base == "" || len(base) < 2 || strings.ContainsAny(base, "0123456789") {
			continue
		}
		switch base {
		case "odd", "even", "first", "last", "active", "selected", "current", "on", "hover", "open", "show", "hide":
			continue
		}
		keep[base] = true
	}
	out := make([]string, 0, len(keep))
	for k := range keep {
		out = append(out, k)
	}
	sort.Strings(out)
	return strings.Join(out, " ")
}

func cleanTitle(s string) string {
	s = normText(s)
	s = leadingDateRE.ReplaceAllString(s, "")
	s = titleDateTailRE.ReplaceAllString(s, "")
	s = titleTimeTailRE.ReplaceAllString(s, "")
	return normText(s)
}

func domainOf(raw string) string {
	u, err := url.Parse(raw)
	if err != nil {
		return ""
	}
	return strings.ToLower(u.Host)
}

func canonicalizeURL(baseRaw, href string) string {
	href = strings.TrimSpace(href)
	if href == "" {
		return ""
	}
	h, err := url.Parse(href)
	if err != nil {
		return ""
	}
	var base *url.URL
	if baseRaw != "" {
		base, _ = url.Parse(baseRaw)
	}
	abs := h
	if base != nil {
		abs = base.ResolveReference(h)
	}
	if abs.Scheme == "" {
		abs.Scheme = "http"
	}
	abs.Scheme = strings.ToLower(abs.Scheme)
	abs.Host = strings.ToLower(abs.Host)
	q := abs.Query()
	for k := range q {
		if trackingParams[strings.ToLower(k)] {
			q.Del(k)
		}
	}
	keys := make([]string, 0, len(q))
	for k := range q {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	var pairs []string
	for _, k := range keys {
		vs := q[k]
		sort.Strings(vs)
		for _, v := range vs {
			pairs = append(pairs, url.QueryEscape(k)+"="+url.QueryEscape(v))
		}
	}
	abs.RawQuery = strings.Join(pairs, "&")
	abs.Fragment = ""
	return abs.String()
}

func isSectionURL(raw string) bool {
	u, err := url.Parse(raw)
	if err != nil {
		return false
	}
	p := u.Path
	if p == "" && u.Opaque != "" {
		p = u.Opaque
	}
	if regexp.MustCompile(`\d`).MatchString(p) || u.RawQuery != "" {
		return false
	}
	if strings.HasSuffix(p, "/") || p == "" {
		return true
	}
	last := p
	if i := strings.LastIndex(p, "/"); i >= 0 {
		last = p[i+1:]
	}
	if !strings.Contains(last, ".") {
		return true
	}
	return sectionLastRE.MatchString(last)
}

func camelTokens(s string) []string {
	var out []string
	var cur strings.Builder
	flush := func() {
		if cur.Len() > 0 {
			out = append(out, strings.ToLower(cur.String()))
			cur.Reset()
		}
	}
	var prev rune
	for i, r := range s {
		if unicode.IsUpper(r) && i > 0 && (unicode.IsLower(prev) || unicode.IsDigit(prev)) {
			flush()
		}
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			cur.WriteRune(r)
		} else {
			flush()
		}
		prev = r
	}
	flush()
	return out
}

// restoreUnicodePath mirrors Python's urlunparse: non-ASCII UTF-8 bytes in a
// URL path stay as characters, while ASCII escapes such as %2F are preserved.
func restoreUnicodePath(raw string) string {
	head, tail := raw, ""
	if i := strings.IndexByte(raw, '?'); i >= 0 {
		head, tail = raw[:i], raw[i:]
	}
	var b strings.Builder
	for i := 0; i < len(head); {
		if head[i] == '%' && i+2 < len(head) {
			hi, ok1 := hexByte(head[i+1])
			lo, ok2 := hexByte(head[i+2])
			if ok1 && ok2 {
				v := hi<<4 | lo
				if v >= 0x80 {
					b.Write([]byte{v})
					i += 3
					continue
				}
			}
		}
		b.WriteByte(head[i])
		i++
	}
	return b.String() + tail
}

func hexByte(c byte) (byte, bool) {
	switch {
	case c >= '0' && c <= '9':
		return c - '0', true
	case c >= 'a' && c <= 'f':
		return c - 'a' + 10, true
	case c >= 'A' && c <= 'F':
		return c - 'A' + 10, true
	}
	return 0, false
}
