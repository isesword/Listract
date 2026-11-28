package listextract

import (
	"math"
	"sort"
	"strings"

	"golang.org/x/net/html"
)

type groupSpec struct {
	sig   string
	group []*html.Node
	loose bool
}

func analyzeHTML(doc *html.Node, baseURL string, clickLinks map[string]*ClickLink, maxCandidates int) *Analysis {
	if maxCandidates <= 0 {
		maxCandidates = 30
	}
	for _, bad := range q(doc, "//script|//style|//noscript") {
		if bad.NextSibling != nil && bad.NextSibling.Type == html.TextNode {
			removeNode(bad.NextSibling)
		}
		removeNode(bad)
	}
	pageText := normText(textContent(doc))
	pageLen := maxInt(1, textLen(pageText))
	pageHasMain, pageMainLen, pageMainShare := mainRegionStats(doc, pageLen)
	totalEl := maxInt(1, len(q(doc, "//*")))
	pageLinks := len(q(doc, "//a[@href]"))
	pageTables := len(q(doc, "//table"))
	pageInputs := len(q(doc, "//input|//select|//textarea"))
	pageForms := len(q(doc, "//form"))
	pageImgs := len(q(doc, "//img"))
	anchorCounts := map[string]int{}
	for _, a := range q(doc, "//a[@href]") {
		abs := canonicalizeURL(baseURL, strings.TrimSpace(attr(a, "href")))
		if abs != "" {
			anchorCounts[abs]++
		}
	}
	proseRatio, proseChars := proseStats(doc)
	article := articleStats(doc, pageText, pageLen)
	pagiRegion := paginationRegions(doc, pageLen)
	selects, provLabels, numericRows, provClick, yearClick, labels, filterSig := filterSignal(doc, pageText)

	analysis := &Analysis{
		PageTextLen: pageLen, PageLinks: pageLinks, PageTables: pageTables,
		PageInputs: pageInputs, PageForms: pageForms, PageImgs: pageImgs,
		PageHasMain: pageHasMain, PageMainTextLen: pageMainLen, PageMainShare: pageMainShare,
		ProseRatio: round3(proseRatio), ProseChars: proseChars,
		PageAnchors: len(anchorCounts), PageText: truncRunes(pageText, 2000),
		ArticleNav: article.Nav, ArticleTextChars: article.TextChars,
		ArticleTextShare: article.TextShare, ArticleLinkDensity: article.LinkDensity,
		ArticleBlockHint: article.BlockHint, ArticleBlockTag: article.BlockTag,
		ArticleProseChars: article.ProseChars, ArticleProseShare: article.ProseShare,
		ArticleProseDensity: article.ProseDensity, H1Count: article.H1Count,
		H1Len: article.H1Len, TitleLen: article.TitleLen, TitleText: article.TitleText,
		H1Text: article.H1Text, PDFLinks: article.PDFLinks, AttachmentLinks: article.Attachments,
		ArticleMeta: article.Meta, ArticleMetaCount: article.MetaCount,
		PageURL: baseURL, Selects: selects, ProvLabels: provLabels,
		NumericRows: numericRows, ProvClick: provClick, YearClick: yearClick,
		Labels: labels, FilterSignal: filterSig,
	}

	var candidates []*Candidate
	preOf := map[*Candidate]int{}
	var creation []int
	var parentIdx [][]int
	owner := map[int][]int{}
	nodeIdx := map[*html.Node]int{}
	seen := map[int]map[string]bool{}
	stack := make([]*html.Node, 0, 64)
	carouselAnc := make([]bool, 0, 64)
	carousels := 0

	appendCandidate := func(el *html.Node, myIdx int, spec groupSpec, entries []Entry, navCount int, textOnly bool, kids []*html.Node, pageLen, totalEl int) {
		_ = textOnly
		n := len(entries)
		ancNav, ancHeader, ancFooter, ancAside, ancArticle, ancMain, inContent, roleNav, roleHeader, roleFooter, roleAside, roleContent, roleGeneric, role := nodeRole(el)
		legal := entryRatio(entries, legalEntryRE, "title")
		placeholder := entryRatio(entries, placeholderRE, "title")
		attachment := entryRatio(entries, attachmentEntryRE, "url")
		titleLens := make([]int, 0, n)
		textLens := make([]int, 0, n)
		for _, e := range entries {
			titleLens = append(titleLens, runeLen(e.Title))
			textLens = append(textLens, textLen(normText(e.Text)))
		}
		titleMean := sumInts(titleLens) / float64(n)
		titleStd := 0.0
		for _, x := range titleLens {
			titleStd += math.Pow(float64(x)-titleMean, 2)
		}
		titleStd = math.Sqrt(titleStd / float64(n))
		dateRatio, kwRatio, yearRatio, detailRatio, extRatio := 0.0, 0.0, 0.0, 0.0, 0.0
		uniqURLs := map[string]bool{}
		uniqTitles := map[string]bool{}
		for _, e := range entries {
			if e.Date != "" {
				dateRatio++
			}
			if e.KW {
				kwRatio++
			}
			if e.Year != "" {
				yearRatio++
			}
			if e.Detail {
				detailRatio++
			}
			if e.External {
				extRatio++
			}
			uniqURLs[e.URL] = true
			uniqTitles[e.TitleKey] = true
		}
		dateRatio /= float64(n)
		kwRatio /= float64(n)
		yearRatio /= float64(n)
		detailRatio /= float64(n)
		extRatio /= float64(n)
		uniqRatio := float64(len(uniqURLs)) / float64(n)
		uniqTitleRatio := float64(len(uniqTitles)) / float64(n)
		navRatio := float64(navCount) / math.Max(1, float64(navCount+n))
		avgLen := float64(sumInts(titleLens)) / float64(n)
		entryTextMean := float64(sumInts(textLens)) / float64(n)
		summaryCount := 0
		for i, x := range textLens {
			if x >= 40 && float64(x) >= 1.8*math.Max(1, float64(runeLen(entries[i].Title))) {
				summaryCount++
			}
		}
		entrySummary := float64(summaryCount) / float64(n)
		titleQ := 0.4*math.Min(1, math.Max(0, (avgLen-6)/30)) + 0.3*kwRatio + 0.3*yearRatio

		cls := strings.Join(strings.Fields(class(el)), " ")
		elID := id(el)
		residChars, residShare, residDensity := parentResidual(el, pageLen)
		entryTextMax, textSum := 0, 0
		for _, x := range textLens {
			if x > entryTextMax {
				entryTextMax = x
			}
			textSum += x
		}
		entryTextMaxShare := float64(entryTextMax) / math.Max(1, float64(textSum))
		titleCV := titleStd / math.Max(1.0, titleMean)
		rootCand := 0.0
		if tag(el) == "html" || tag(el) == "body" || len(ancestors(el)) <= 1 {
			rootCand = 1.0
		}
		blScore := boilerplateScore(el)
		share := float64(textLen(textContent(el))) / float64(pageLen)
		prior := 0
		if share >= 0.03 && share <= 0.65 {
			prior = 2
		} else if share > 0.8 {
			prior = -2
		}
		numeric, numericCells := numericRatio(el)
		numPen := 0
		if numeric > 0.25 && numericCells >= 5 {
			numPen = 2
		}
		headingLen, headingBoiler := headingContext(el)
		hidden := hiddenAncestor(el)
		inBody := b2i(containsNode(article.BodyEl, el))
		containsBody := b2i(containsNode(el, article.BodyEl))
		inProse := b2i(containsNode(article.ProseEl, el))
		containsProse := b2i(containsNode(el, article.ProseEl))
		linkTextLen := 0
		for _, a := range q(el, ".//a") {
			linkTextLen += textLen(textContent(a))
		}
		elTextLen := textLen(textContent(el))
		linkDensity := math.Min(1, float64(linkTextLen)/math.Max(1, float64(elTextLen)))
		descCount := len(q(el, ".//*"))
		textDensity := float64(elTextLen) / math.Max(1, float64(descCount))
		depth := len(ancestors(el))
		childCount := len(kids)
		hasPagination := paginationTextRE.MatchString(normText(textContent(el))) ||
			len(q(el, ".//*[contains(@class,'pagination') or contains(@class,'pager') or contains(@class,'pagebox') or contains(@class,'pagebar')]")) > 0
		heuristic := 3*float64(n) + 3*titleQ + 2*dateRatio + uniqRatio + float64(prior) + 1.5*linkDensity -
			3*navRatio - 7*float64(blScore) - 2*float64(numPen)
		if dateRatio+kwRatio+yearRatio < 0.2 && blScore > 0 {
			heuristic -= 1.5 * linkDensity
		}
		tplLast := spec.sig
		if i := strings.LastIndex(tplLast, "|"); i >= 0 {
			tplLast = tplLast[i+1:]
		}
		templateSig := tag(el) + "|" + normCls(cls) + "|" + tplLast
		dupRatio, sectionRatio := 0.0, 0.0
		for _, e := range entries {
			if anchorCounts[e.URL] > 1 {
				dupRatio++
			}
			if isSectionURL(e.URL) {
				sectionRatio++
			}
		}
		dupRatio /= float64(n)
		sectionRatio /= float64(n)
		clickEntries := 0
		for _, e := range entries {
			if e.LinkMode == "click" {
				clickEntries++
			}
		}
		linkMode := ""
		if clickEntries > 0 {
			if clickEntries == n {
				linkMode = "click"
			} else {
				linkMode = "mixed"
			}
		}
		imgItems, shortItems := 0, 0
		for _, child := range spec.group {
			if len(q(child, ".//img")) > 0 {
				imgItems++
			}
			if textLen(textContent(child)) <= 12 {
				shortItems++
			}
		}
		ancCands := []int{}
		for i := len(stack) - 2; i >= 0; i-- {
			if ai, ok := nodeIdx[stack[i]]; ok {
				if cs, ok := owner[ai]; ok {
					ancCands = cs
					break
				}
			}
		}
		pre := len(candidates)
		owner[myIdx] = append(owner[myIdx], pre)
		creation = append(creation, pre)
		parentIdx = append(parentIdx, ancCands)
		linkStatus := ""
		if clickEntries > 0 {
			linkStatus = "resolved"
		}
		cand := &Candidate{
			Tag: tag(el), Cls: truncRunes(cls, 120), ID: truncRunes(elID, 60),
			Family: familySig(el), TemplateSig: templateSig, Sig: spec.sig, Loose: spec.loose,
			ElIdx: myIdx, Selector: domPath(el), N: n, LinkMode: linkMode, LinkStatus: linkStatus,
			ClickEntries: clickEntries, Score: round3(heuristic), Heuristic: round3(heuristic),
			DateRatio: round3(dateRatio), KWRatio: round3(kwRatio), YearRatio: round3(yearRatio),
			DetailRatio: round3(detailRatio), ExtRatio: round3(extRatio), UniqRatio: round3(uniqRatio),
			UniqTitle: round3(uniqTitleRatio), TitleLenStd: math.RoundToEven(titleStd*100) / 100,
			NavRatio: round3(navRatio), AvgLen: math.RoundToEven(avgLen*10) / 10, BLScore: blScore,
			NumericRatio: round3(numeric), NumericCells: numericCells, Share: round3(share),
			Prior: prior, LinkDensity: round3(linkDensity), TextDensity: round3(textDensity),
			Depth: depth, ChildCount: childCount, ChildRatio: round3(float64(n) / math.Max(1, float64(childCount))),
			IsTable: tag(el) == "table" || len(q(el, ".//table")) > 0, HasPagination: hasPagination,
			CtxLandmark: b2i(inLandmark(el)), CtxNavTok: contextTokens(el, navTokens),
			CtxFooterTok: contextTokens(el, footerTokens), CtxWidgetTok: contextTokens(el, widgetTokens),
			HeadingLen: headingLen, HeadingBoiler: headingBoiler, HiddenAnc: b2i(hidden),
			InArticleBody: inBody, ContainsBody: containsBody, InArticlePr: inProse, ContainsPr: containsProse,
			SingleRow: b2i(n == 1), EntryTextMean: math.RoundToEven(entryTextMean*100) / 100,
			EntryTitleMean: math.RoundToEven(titleMean*100) / 100, EntrySummary: round3(entrySummary),
			EntryMaxShare: round3(entryTextMaxShare), EntryTitleCV: round3(titleCV), RootCand: rootCand,
			ParentResidChars: residChars, ParentResidShare: residShare, ParentResidDens: residDensity,
			AncNav: ancNav, AncHeader: ancHeader, AncFooter: ancFooter, AncAside: ancAside,
			AncArticle: ancArticle, AncMain: ancMain, InContent: inContent,
			RoleNav: roleNav, RoleHeader: roleHeader, RoleFooter: roleFooter, RoleAside: roleAside,
			RoleContent: roleContent, RoleGeneric: roleGeneric,
			LegalRatio: round3(legal), Placeholder: round3(placeholder), Attachment: round3(attachment),
			DupRatio: round3(dupRatio), SectionRatio: round3(sectionRatio), NearPagi: nearPagination(el, pagiRegion),
			MoreLink: nearMore(el), ImgItemRatio: round3(float64(imgItems) / math.Max(1, float64(len(spec.group)))),
			ShortItemRatio: round3(float64(shortItems) / math.Max(1, float64(len(spec.group)))),
			Pos:            round3(float64(myIdx) / math.Max(1, float64(totalEl))),
		}
		if role == "" {
			role = "generic"
		}
		cand.ArticleRelated = b2i(inContent == 1 && article.TextShare >= 0.25 && share <= 0.35)
		cand.Entries = append([]Entry(nil), entries...)
		if len(entries) > 3 {
			cand.Samples = append([]Entry(nil), entries[:3]...)
		} else {
			cand.Samples = append([]Entry(nil), entries...)
		}
		preOf[cand] = pre
		candidates = append(candidates, cand)
	}

	seq := 0
	var walk func(*html.Node)
	walk = func(el *html.Node) {
		if el.Type != html.ElementNode {
			if el.Type == html.CommentNode {
				seq++
			}
			for c := el.FirstChild; c != nil; c = c.NextSibling {
				walk(c)
			}
			return
		}
		myIdx := seq
		seq++
		nodeIdx[el] = myIdx
		parent := el.Parent
		for len(stack) > 0 && stack[len(stack)-1] != parent {
			stack = stack[:len(stack)-1]
			carouselAnc = carouselAnc[:len(carouselAnc)-1]
		}
		insideCarousel := false
		for _, v := range carouselAnc {
			if v {
				insideCarousel = true
				break
			}
		}
		if carouselHintRE.MatchString(class(el)+" "+id(el)) && !insideCarousel {
			hasTok := false
			for k := range attrTokens(el) {
				if carouselTokens[k] {
					hasTok = true
					break
				}
			}
			if hasTok && len(q(el, ".//img")) >= 2 {
				carousels++
				insideCarousel = true
			}
		}
		stack = append(stack, el)
		carouselAnc = append(carouselAnc, insideCarousel)

		kids := children(el)
		singleDiv := tag(el) == "div" && len(kids) == 1 && !inLandmark(el) &&
			listClassRE.MatchString(class(el)+" "+id(el)) && len(children(kids[0])) > 0 && tag(kids[0]) == "div" && len(q(kids[0], ".//a[@href]")) > 0
		if len(kids) < 2 && !((setOf("ul", "ol", "table", "tbody", "dl")[tag(el)] && len(kids) >= 1 && !inLandmark(el)) || singleDiv) {
			for c := el.FirstChild; c != nil; c = c.NextSibling {
				walk(c)
			}
			return
		}

		groupOrder := []string{}
		groups := map[string][]*html.Node{}
		for _, child := range kids {
			sig := nodeSig(child)
			if _, ok := groups[sig]; !ok {
				groupOrder = append(groupOrder, sig)
			}
			groups[sig] = append(groups[sig], child)
		}
		specs := []groupSpec{}
		for _, sig := range groupOrder {
			if len(groups[sig]) >= 2 {
				specs = append(specs, groupSpec{sig: sig, group: groups[sig]})
			}
		}
		if len(groups) > 1 {
			byTagOrder := []string{}
			byTag := map[string][]*html.Node{}
			for _, child := range kids {
				t := tag(child)
				if _, ok := byTag[t]; !ok {
					byTagOrder = append(byTagOrder, t)
				}
				byTag[t] = append(byTag[t], child)
			}
			for _, t := range byTagOrder {
				if len(byTag[t]) >= 3 {
					specs = append(specs, groupSpec{sig: "LOOSE|" + t, group: byTag[t], loose: true})
				}
			}
		}
		if tag(el) == "div" || tag(el) == "section" {
			if !inLandmark(el) && len(kids) >= 2 {
				for _, sig := range groupOrder {
					group := groups[sig]
					if len(group) >= 2 {
						all := true
						for _, c := range group {
							if tag(c) != "div" && tag(c) != "li" && tag(c) != "article" {
								all = false
								break
							}
						}
						if all {
							specs = append(specs, groupSpec{sig: "CARD|" + sig, group: group})
						}
					}
				}
			}
		}
		if len(kids) >= 1 && len(kids) <= 3 && setOf("ul", "ol", "table", "tbody", "dl")[tag(el)] && !inLandmark(el) {
			specs = append(specs, groupSpec{sig: "SINGLE|" + tag(el), group: kids})
		}
		if singleDiv {
			specs = append(specs, groupSpec{sig: "SINGLE|div", group: kids})
		}

		if seen[myIdx] == nil {
			seen[myIdx] = map[string]bool{}
		}
		for _, spec := range specs {
			if seen[myIdx][spec.sig] {
				continue
			}
			seen[myIdx][spec.sig] = true
			entries := []Entry{}
			navCount := 0
			textOnly := len(q(el, ".//a[@href]")) == 0 && setOf("ul", "ol", "dl")[tag(el)] && listClassRE.MatchString(class(el)+" "+id(el))
			for _, child := range spec.group {
				click := clickLinks[xpathPath(child)]
				e := makeEntry(child, baseURL, click, textOnly)
				if e == nil {
					navCount++
					continue
				}
				entries = append(entries, *e)
			}
			if len(entries) < 2 {
				keep := len(entries) == 1 && len(spec.group) <= 3 &&
					(setOf("ul", "ol", "table", "tbody", "dl")[tag(el)] || spec.sig == "SINGLE|div") && !inLandmark(el)
				if !keep {
					continue
				}
			}
			appendCandidate(el, myIdx, spec, entries, navCount, textOnly, kids, pageLen, totalEl)
		}
		for c := el.FirstChild; c != nil; c = c.NextSibling {
			walk(c)
		}
	}
	walk(doc)
	analysis.PageCarousels = carousels

	sort.SliceStable(candidates, func(i, j int) bool { return candidates[i].Score > candidates[j].Score })
	for i, c := range candidates {
		c.RawRank = i
	}
	rankOf := map[int]int{}
	for rank, c := range candidates {
		rankOf[preOf[c]] = rank
	}
	for _, c := range candidates {
		ranks := []int{}
		if pre := preOf[c]; pre < len(parentIdx) {
			for _, j := range parentIdx[pre] {
				if r, ok := rankOf[j]; ok {
					ranks = append(ranks, r)
				}
			}
		}
		if len(ranks) == 0 {
			c.ParentCand = -1
		} else {
			best := ranks[0]
			for _, r := range ranks[1:] {
				if r < best {
					best = r
				}
			}
			if best >= 0 && best < maxCandidates {
				c.ParentCand = best
			} else {
				c.ParentCand = -1
			}
		}
	}
	if len(candidates) > maxCandidates {
		candidates = candidates[:maxCandidates]
	}
	analysis.Candidates = candidates
	return analysis
}

func sumInts(xs []int) float64 {
	s := 0
	for _, x := range xs {
		s += x
	}
	return float64(s)
}
