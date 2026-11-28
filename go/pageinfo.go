package listextract

import (
	"math"
	"strings"

	"golang.org/x/net/html"
)

type articleInfo struct {
	Nav          bool
	TextChars    int
	TextShare    float64
	LinkDensity  float64
	BlockHint    int
	BlockTag     string
	ProseChars   int
	ProseShare   float64
	ProseDensity float64
	H1Count      int
	H1Len        int
	TitleLen     int
	TitleText    string
	H1Text       string
	Meta         int
	MetaCount    int
	PDFLinks     int
	Attachments  int
	BodyEl       *html.Node
	ProseEl      *html.Node
}

func articleStats(doc *html.Node, pageText string, pageLen int) articleInfo {
	var titleParts []string
	for _, t := range q(doc, "//title") {
		titleParts = append(titleParts, textContent(t))
	}
	title := normText(strings.Join(titleParts, " "))
	h1s := q(doc, "//h1")
	var h1Parts []string
	for _, h := range h1s {
		h1Parts = append(h1Parts, textContent(h))
	}
	h1Text := normText(strings.Join(h1Parts, " "))

	bestChars, bestDensity, bestHint, bestScore := 0, 1.0, 0, 0.0
	bestTag := ""
	var bestEl *html.Node
	proseChars, proseDensity := 0, 1.0
	var proseEl *html.Node

	walk := func(n *html.Node) {
		if n.Type != html.ElementNode {
			return
		}
		t := tag(n)
		if !articleBlockTags[t] {
			return
		}
		switch t {
		case "body", "html", "nav", "header", "footer", "aside":
			return
		}
		cls := class(n) + " " + id(n)
		txt := normText(textContent(n))
		l := textLen(txt)
		if l < 120 {
			return
		}
		linkChars := 0
		for _, a := range q(n, ".//a") {
			linkChars += textLen(normText(textContent(a)))
		}
		density := float64(linkChars) / math.Max(1, float64(l))
		score := float64(l) * math.Max(0, 1.0-density)
		hint := 0
		if articleHintRE.MatchString(cls) {
			hint = 1
			score *= 1.15
		}
		if score > bestScore {
			bestChars, bestDensity, bestHint, bestTag, bestScore = l, density, hint, t, score
			bestEl = n
		}
		if density <= 0.35 && l > proseChars && t != "table" && t != "tbody" && t != "tr" && t != "td" && t != "th" {
			proseChars = l
			proseDensity = density
			proseEl = n
		}
	}
	var walkAll func(*html.Node)
	walkAll = func(n *html.Node) {
		walk(n)
		for c := n.FirstChild; c != nil; c = c.NextSibling {
			walkAll(c)
		}
	}
	walkAll(doc)

	pdfLinks, attachments := 0, 0
	for _, a := range q(doc, "//a") {
		href := strings.ToLower(attr(a, "href"))
		text := normText(textContent(a))
		if strings.Contains(href, ".pdf") {
			pdfLinks++
		}
		if strings.Contains(text, "附件") || strings.Contains(text, "下载") {
			attachments++
		}
	}
	return articleInfo{
		Nav:          articleNavRE.MatchString(pageText),
		TextChars:    bestChars,
		TextShare:    round3(float64(bestChars) / math.Max(1, float64(pageLen))),
		LinkDensity:  round3(bestDensity),
		BlockHint:    bestHint,
		BlockTag:     bestTag,
		ProseChars:   proseChars,
		ProseShare:   round3(float64(proseChars) / math.Max(1, float64(pageLen))),
		ProseDensity: round3(proseDensity),
		H1Count:      len(h1s),
		H1Len:        textLen(h1Text),
		TitleLen:     textLen(title),
		TitleText:    truncRunes(title, 300),
		H1Text:       truncRunes(h1Text, 300),
		Meta:         b2i(articleMetaRE.MatchString(pageText)),
		MetaCount:    len(articleMetaRE.FindAllString(pageText, -1)),
		PDFLinks:     pdfLinks,
		Attachments:  attachments,
		BodyEl:       bestEl,
		ProseEl:      proseEl,
	}
}

func paginationRegions(doc *html.Node, pageLen int) map[*html.Node]bool {
	region := map[*html.Node]bool{}
	walk := func(n *html.Node) {
		if n.Type != html.ElementNode {
			return
		}
		hasCls := false
		for k := range attrTokens(n) {
			if paginationClassTokens[k] {
				hasCls = true
				break
			}
		}
		if !hasCls {
			if len(children(n)) > 30 || !paginationTextRE.MatchString(normText(textContent(n))) {
				return
			}
		}
		for cur := n; cur != nil && cur.Type == html.ElementNode; cur = cur.Parent {
			if region[cur] {
				break
			}
			if pageLen > 0 && textLen(normText(textContent(cur))) > int(0.85*float64(pageLen)) {
				break
			}
			region[cur] = true
		}
	}
	var walkAll func(*html.Node)
	walkAll = func(n *html.Node) {
		walk(n)
		for c := n.FirstChild; c != nil; c = c.NextSibling {
			walkAll(c)
		}
	}
	walkAll(doc)
	return region
}

func nearPagination(n *html.Node, region map[*html.Node]bool) int {
	cur := n
	for i := 0; i < 6 && cur != nil && cur.Type == html.ElementNode; i++ {
		if region[cur] {
			return 1
		}
		cur = cur.Parent
	}
	return 0
}

func nearMore(n *html.Node) int {
	cur := n
	for levels := 0; cur != nil && cur.Type == html.ElementNode && levels < 3; levels++ {
		p := cur.Parent
		if p == nil || p.Type != html.ElementNode {
			break
		}
		sibs := children(p)
		idx := -1
		for i, s := range sibs {
			if s == cur {
				idx = i
				break
			}
		}
		if idx < 0 {
			break
		}
		startNext := idx + 1
		endNext := minInt(len(sibs), idx+1+4)
		startPrev := maxInt(0, idx-4)
		for _, group := range [][]*html.Node{sibs[startNext:endNext], sibs[startPrev:idx]} {
			for _, s := range group {
				if textLen(textContent(s)) > 60 {
					continue
				}
				for _, a := range q(s, ".//a[@href]") {
					if moreTextRE.MatchString(normText(textContent(a))) {
						return 1
					}
				}
			}
		}
		if len(sibs) > 1 {
			break
		}
		cur = p
	}
	return 0
}

func filterSignal(doc *html.Node, pageText string) (selects, provLabels, numericRows, provClick, yearClick, labels int, signal bool) {
	selects = len(q(doc, "//select"))
	for _, p := range provinces {
		if strings.Contains(pageText, p) {
			provLabels++
		}
	}
	for _, tr := range q(doc, "//tr") {
		cells := q(tr, "./td|./th")
		if len(cells) < 3 {
			continue
		}
		nums := 0
		for _, c := range cells {
			if numRE.MatchString(normText(textContent(c))) {
				nums++
			}
		}
		if nums >= 2 {
			numericRows++
		}
	}
	for _, e := range q(doc, "//a|//button|//li|//label|//span") {
		tx := normText(textContent(e))
		prov := false
		for _, p := range provinces {
			if tx == p || (strings.HasPrefix(tx, p) && runeLen(tx) <= runeLen(p)+6) {
				prov = true
				break
			}
		}
		if prov {
			provClick++
		}
		if yearClickRE.MatchString(tx) {
			yearClick++
		}
	}
	for _, k := range []string{"省份", "年份", "科类", "批次", "类型", "选科", "专业", "生源地", "录取批次"} {
		if strings.Contains(pageText, k+"：") || strings.Contains(pageText, k+":") {
			labels++
		}
	}
	signal = selects >= 2 ||
		(labels >= 2 && provLabels >= 8 && numericRows >= 3) ||
		(numericRows >= 5 && (selects >= 1 || yearClick >= 2)) ||
		(provClick >= 8 && yearClick >= 2 && numericRows >= 3)
	return
}
