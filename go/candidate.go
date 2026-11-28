package listextract

import (
	"math"
	"strings"

	"golang.org/x/net/html"
)

func nodeSig(n *html.Node) string {
	kids := children(n)
	tags := make([]string, 0, 6)
	for i, k := range kids {
		if i >= 6 {
			break
		}
		tags = append(tags, tag(k))
	}
	return tag(n) + "|" + normCls(class(n)) + "|" + strings.Join(tags, ",")
}

func familySig(n *html.Node) string { return nodeSig(n) }

func domPath(n *html.Node) string {
	var parts []string
	cur := n
	for cur != nil && cur.Type == html.ElementNode && len(parts) < 4 {
		bit := tag(cur)
		if id(cur) != "" {
			bit += "#" + id(cur)
		} else if class(cur) != "" {
			fields := strings.Fields(class(cur))
			if len(fields) > 2 {
				fields = fields[:2]
			}
			bit += "." + strings.Join(fields, ".")
		}
		parts = append(parts, bit)
		cur = cur.Parent
	}
	for i, j := 0, len(parts)-1; i < j; i, j = i+1, j-1 {
		parts[i], parts[j] = parts[j], parts[i]
	}
	return strings.Join(parts, " > ")
}

func truncRunes(s string, n int) string {
	r := []rune(s)
	if len(r) <= n {
		return s
	}
	return string(r[:n])
}

func attrTokens(n *html.Node) map[string]bool {
	out := map[string]bool{}
	for _, name := range strings.Fields(class(n) + " " + id(n)) {
		for _, tok := range camelTokens(name) {
			if tok != "" {
				out[tok] = true
			}
		}
	}
	return out
}

func contextTokens(n *html.Node, vocab map[string]bool) int {
	hits := map[string]bool{}
	for cur := n; cur != nil && cur.Type == html.ElementNode; cur = cur.Parent {
		for k := range attrTokens(cur) {
			if vocab[k] {
				hits[k] = true
			}
		}
	}
	return len(hits)
}

func bestAnchor(entry *html.Node) (string, string) {
	anchors := q(entry, ".//a[@href]")
	if tag(entry) == "a" && strings.TrimSpace(attr(entry, "href")) != "" {
		anchors = append([]*html.Node{entry}, anchors...)
	}
	var best *html.Node
	bestScore := -1
	for _, a := range anchors {
		title := normText(textContent(a))
		href := strings.TrimSpace(attr(a, "href"))
		if href == "" || strings.HasPrefix(href, "javascript:") || strings.HasPrefix(href, "#") {
			continue
		}
		score := runeLen(title)
		if detailRE.MatchString(href) {
			score += 10
		}
		if scoreRE.MatchString(title) {
			score += 5
		}
		if yearRE.MatchString(title) {
			score += 5
		}
		if runeLen(title) >= 4 && score > bestScore {
			best, bestScore = a, score
		}
	}
	if best == nil {
		for _, a := range anchors {
			if strings.TrimSpace(attr(a, "href")) != "" {
				best = a
				break
			}
		}
	}
	if best == nil {
		return "", ""
	}
	title := cleanTitle(textContent(best))
	if title == "" {
		var heads []string
		for _, h := range q(entry, ".//h1|.//h2|.//h3|.//h4|.//h5|.//h6|.//span|.//p") {
			t := normText(textContent(h))
			if runeLen(t) >= 6 && !navWords[t] {
				heads = append(heads, t)
			}
		}
		if len(heads) > 0 {
			title = longest(heads)
		}
	}
	return title, strings.TrimSpace(attr(best, "href"))
}

func longest(xs []string) string {
	best := ""
	for _, x := range xs {
		if runeLen(x) > runeLen(best) {
			best = x
		}
	}
	return best
}

type ClickLink struct {
	URL        string `json:"url"`
	Title      string `json:"title"`
	Date       string `json:"date"`
	LinkStatus string `json:"link_status"`
}

func makeEntry(el *html.Node, baseURL string, click *ClickLink, allowText bool) *Entry {
	linkMode := ""
	var title, hrefAbs, clickStatus string
	if click != nil && click.URL != "" {
		title = cleanTitle(click.Title)
		if title == "" {
			title = cleanTitle(normText(textContent(el)))
		}
		hrefAbs = canonicalizeURL(baseURL, click.URL)
		linkMode = "click"
		clickStatus = click.LinkStatus
		if clickStatus == "" {
			clickStatus = "resolved"
		}
	} else {
		var href string
		title, href = bestAnchor(el)
		if href != "" {
			hrefAbs = canonicalizeURL(baseURL, href)
		}
		generic := setOf("在线浏览", "查看详细", "阅读全文", "了解更多", "详情", "more", "MORE")
		if (hrefAbs != "" || allowText) && (title == "" || generic[title] || runeLen(title) < 8) {
			heads := q(el, ".//h1|.//h2|.//h3|.//h4")
			var hs []string
			if len(heads) == 0 {
				heads = q(el, ".//h5|.//h6|.//span|.//p")
			}
			for _, h := range heads {
				t := normText(textContent(h))
				if runeLen(t) >= 6 && !generic[t] && !navWords[t] && !dateRE.MatchString(t) {
					hs = append(hs, t)
				}
			}
			if len(hs) > 0 {
				title = longest(hs)
			}
		}
	}
	if allowText && hrefAbs == "" {
		linkMode = "text"
	}
	if title == "" || runeLen(title) < 4 || (hrefAbs == "" && !allowText) {
		return nil
	}
	if navWords[title] || runeLen(title) < 6 {
		return nil
	}
	entryText := normText(textContent(el))
	date := clickDate(click)
	if date == "" {
		if m := dateRE.FindString(entryText); m != "" {
			date = m
		} else if m := dateRE.FindString(title); m != "" {
			date = m
		}
	}
	yearM := yearRE.FindString(title + " " + entryText)
	return &Entry{
		Title:      truncRunes(title, 200),
		TitleKey:   truncRunes(cleanTitle(title), 200),
		URL:        hrefAbs,
		Text:       truncRunes(entryText, 300),
		Date:       date,
		Year:       yearM,
		KW:         scoreRE.MatchString(title),
		Detail:     true,
		External:   false,
		LinkMode:   linkMode,
		LinkStatus: clickStatus,
	}
}

func clickDate(c *ClickLink) string {
	if c == nil {
		return ""
	}
	return c.Date
}

func entryRatio(entries []Entry, re interface{ MatchString(string) bool }, field string) float64 {
	if len(entries) == 0 {
		return 0
	}
	hits := 0
	for _, e := range entries {
		v := e.Title
		if field == "url" {
			v = e.URL
		}
		if field == "title" && v == "" {
			v = e.Text
		}
		if re.MatchString(v) {
			hits++
		}
	}
	return float64(hits) / float64(len(entries))
}

func boilerplateScore(n *html.Node) int {
	hits := map[string]bool{}
	for _, x := range boilerRE.FindAllString(class(n)+" "+id(n), -1) {
		hits[x] = true
	}
	for _, anc := range ancestors(n) {
		for _, x := range boilerRE.FindAllString(class(anc)+" "+id(anc)+" "+tag(anc), -1) {
			hits[x] = true
		}
		switch tag(anc) {
		case "header", "footer", "nav", "aside":
			hits[tag(anc)] = true
		}
	}
	return len(hits)
}

func numericRatio(n *html.Node) (float64, int) {
	numeric, total := 0, 0
	for _, cell := range q(n, ".//td|.//th") {
		total++
		if numRE.MatchString(normText(textContent(cell))) {
			numeric++
		}
	}
	return float64(numeric) / math.Max(1, float64(total)), numeric
}

func inLandmark(n *html.Node) bool {
	for cur := n; cur != nil && cur.Type == html.ElementNode; cur = cur.Parent {
		switch tag(cur) {
		case "nav", "header", "footer", "aside":
			return true
		}
	}
	return false
}

func hiddenAncestor(n *html.Node) bool {
	for cur := n; cur != nil && cur.Type == html.ElementNode; cur = cur.Parent {
		if hasAttr(cur, "hidden") || strings.EqualFold(attr(cur, "aria-hidden"), "true") {
			return true
		}
		style := strings.ToLower(strings.ReplaceAll(attr(cur, "style"), " ", ""))
		if strings.Contains(style, "display:none") || strings.Contains(style, "visibility:hidden") {
			return true
		}
		for k := range attrTokens(cur) {
			if hiddenTokens[k] {
				return true
			}
		}
	}
	return false
}

func headingContext(n *html.Node) (int, int) {
	cur := n
	for level := 0; level < 4 && cur != nil; level++ {
		for prev := prevElement(cur); prev != nil; prev = prevElement(prev) {
			t := tag(prev)
			toks := attrTokens(prev)
			match := headingTags[t]
			for tok := range toks {
				if headingTokenRE.MatchString(tok) {
					match = true
					break
				}
			}
			if match {
				txt := normText(textContent(prev))
				if l := textLen(txt); l > 0 && l <= 100 {
					boiler := 0
					if boilerHeadingRE.MatchString(txt) {
						boiler = 1
					}
					return l, boiler
				}
			}
		}
		cur = cur.Parent
	}
	return 0, 0
}

func nodeRole(n *html.Node) (ancNav, ancHeader, ancFooter, ancAside, ancArticle, ancMain, inContent, roleNav, roleHeader, roleFooter, roleAside, roleContent, roleGeneric int, role string) {
	tags := map[string]bool{}
	for cur := n; cur != nil && cur.Type == html.ElementNode; cur = cur.Parent {
		tags[tag(cur)] = true
	}
	ancNav = b2i(tags["nav"])
	ancHeader = b2i(tags["header"])
	ancFooter = b2i(tags["footer"])
	ancAside = b2i(tags["aside"])
	ancArticle = b2i(tags["article"])
	ancMain = b2i(tags["main"])
	inContent = b2i(tags["article"] || tags["main"])
	role = "generic"
	switch {
	case tags["footer"]:
		role = "footer"
	case tags["nav"]:
		role = "nav"
	case tags["header"]:
		role = "header"
	case tags["aside"]:
		role = "aside"
	case tags["article"] || tags["main"]:
		role = "content"
	}
	roleNav = b2i(role == "nav")
	roleHeader = b2i(role == "header")
	roleFooter = b2i(role == "footer")
	roleAside = b2i(role == "aside")
	roleContent = b2i(role == "content")
	roleGeneric = b2i(role == "generic")
	return
}

func b2i(b bool) int {
	if b {
		return 1
	}
	return 0
}

func mainRegionStats(doc *html.Node, pageLen int) (int, int, float64) {
	nodes := q(doc, "//main|//article")
	if len(nodes) == 0 {
		return 0, 0, 0
	}
	best := nodes[0]
	bestLen := -1
	for _, n := range nodes {
		l := textLen(normText(textContent(n)))
		if l > bestLen {
			best, bestLen = n, l
		}
	}
	mainLen := textLen(normText(textContent(best)))
	return 1, mainLen, round3(float64(mainLen) / math.Max(1, float64(pageLen)))
}

func proseStats(doc *html.Node) (float64, int) {
	longChars, total := 0, 0
	var walk func(*html.Node)
	walk = func(n *html.Node) {
		if n.Type == html.ElementNode && tag(n) != "a" {
			// lxml node.text is the text before the first child, not all
			// direct text children.
			if n.FirstChild != nil && n.FirstChild.Type == html.TextNode {
				l := textLen(n.FirstChild.Data)
				total += l
				if l >= 60 {
					longChars += l
				}
			}
		}
		for c := n.FirstChild; c != nil; c = c.NextSibling {
			walk(c)
		}
	}
	walk(doc)
	return float64(longChars) / math.Max(1, float64(total)), longChars
}

func parentResidual(el *html.Node, pageLen int) (int, float64, float64) {
	elText := textLen(normText(textContent(el)))
	bestChars := 0
	bestShare := 0.0
	bestDensity := 1.0
	for i, anc := range ancestors(el) {
		if i >= 6 {
			break
		}
		if anc.Type != html.ElementNode {
			continue
		}
		if tag(anc) == "html" || tag(anc) == "body" || tag(anc) == "head" {
			continue
		}
		ancText := textLen(normText(textContent(anc)))
		resid := ancText - elText
		if resid < 30 {
			continue
		}
		linkChars, elLink := 0, 0
		for _, a := range q(anc, ".//a") {
			linkChars += textLen(normText(textContent(a)))
		}
		for _, a := range q(el, ".//a") {
			elLink += textLen(normText(textContent(a)))
		}
		residLink := maxInt(0, linkChars-elLink)
		density := float64(residLink) / math.Max(1, float64(resid))
		if density <= 0.40 && resid > bestChars {
			bestChars = resid
			bestShare = float64(resid) / math.Max(1, float64(pageLen))
			bestDensity = density
		}
	}
	return bestChars, round3(bestShare), round3(bestDensity)
}
