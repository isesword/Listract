package listextract

import (
	"math"
	"sort"
	"strings"
)

// candidateVector projects named candidate features onto the model schema.
// Keeping names (rather than positional arrays) makes Python/Go drift obvious.
func candidateVector(c *Candidate, page *Analysis, names []string) []float64 {
	vals := candidateNamed(c, page)
	out := make([]float64, len(names))
	for i, n := range names {
		out[i] = vals[n]
	}
	return out
}

func candidateNamed(c *Candidate, page *Analysis) map[string]float64 {
	if page == nil {
		page = &Analysis{}
	}
	cands := page.Candidates
	if len(cands) == 0 {
		cands = []*Candidate{c}
	}
	n := float64(c.N)
	pageLen := float64(page.PageTextLen)
	links := float64(page.PageLinks)
	maxN, sumN, maxShare := n, 0.0, c.Share
	for _, x := range cands {
		if float64(x.N) > maxN {
			maxN = float64(x.N)
		}
		sumN += float64(x.N)
		if x.Share > maxShare {
			maxShare = x.Share
		}
	}
	if maxN == 0 {
		maxN = 1
	}
	if sumN == 0 {
		sumN = 1
	}
	rawCls := strings.ToLower(c.Cls)
	hasCls := func(words ...string) float64 {
		for _, w := range words {
			if strings.Contains(rawCls, w) {
				return 1
			}
		}
		return 0
	}
	rankPct := func(get func(*Candidate) float64) float64 {
		if len(cands) <= 1 {
			return 0
		}
		v := get(c)
		above := 0
		for _, x := range cands {
			if get(x) > v {
				above++
			}
		}
		return float64(above) / float64(len(cands))
	}
	tag := strings.ToLower(c.Tag)
	vals := map[string]float64{
		"log_n": math.Log1p(n),
		"uniq":  c.UniqRatio, "date": c.DateRatio, "kw": c.KWRatio, "year": c.YearRatio,
		"detail": c.DetailRatio, "ext": c.ExtRatio, "nav": c.NavRatio, "avg_len": c.AvgLen,
		"numeric": c.NumericRatio, "numeric_cells": float64(c.NumericCells), "share": c.Share,
		"link_density": c.LinkDensity, "text_density": c.TextDensity, "depth": float64(c.Depth),
		"child_ratio": c.ChildRatio, "is_table": b2f(c.IsTable), "has_pagination": b2f(c.HasPagination),
		"pos": c.Pos, "loose": b2f(c.Loose), "uniq_title": c.UniqTitle, "title_len_std": c.TitleLenStd,
		"tag_ul": b2f(tag == "ul"), "tag_table": b2f(tag == "table"), "tag_tbody": b2f(tag == "tbody"),
		"tag_tr": b2f(tag == "tr"), "tag_div": b2f(tag == "div"), "tag_dd": b2f(tag == "dd"),
		"tag_dl": b2f(tag == "dl"), "tag_section": b2f(tag == "section"),
		"is_li_group":      b2f(strings.Split(c.Sig, "|")[0] == "li"),
		"page_textlen_log": math.Log1p(math.Max(0, pageLen)),
		"page_links_log":   math.Log1p(math.Max(0, links)),
		"page_tables":      float64(page.PageTables), "page_inputs": float64(page.PageInputs),
		"page_forms": float64(page.PageForms), "page_imgs": float64(page.PageImgs),
		"page_selects": float64(page.Selects), "page_prov_labels": float64(page.ProvLabels),
		"page_numeric_rows": float64(page.NumericRows), "page_provclick": float64(page.ProvClick),
		"page_yearclick": float64(page.YearClick), "page_labels": float64(page.Labels),
		"cand_count_log": math.Log1p(float64(len(cands))),
		"n_over_links":   n / math.Max(1, links),
		"n_over_text":    n / math.Max(1, pageLen),
		"entry_density":  n / math.Max(1, float64(c.ChildCount)),
		"date_or_year":   math.Max(c.DateRatio, c.YearRatio),
		"kw_or_year":     math.Max(c.KWRatio, c.YearRatio),
		"same_domain":    1 - c.ExtRatio,
		"n_rel_max":      n / math.Max(1, maxN),
		"n_rel_sum":      n / math.Max(1, sumN),
		"n_rank_pct":     rankPct(func(x *Candidate) float64 { return float64(x.N) }),
		"date_rank_pct":  rankPct(func(x *Candidate) float64 { return x.DateRatio }),
		"kw_rank_pct":    rankPct(func(x *Candidate) float64 { return x.KWRatio }),
		"share_rank_pct": rankPct(func(x *Candidate) float64 { return x.Share }),
		"is_max_n":       b2f(n >= maxN), "is_max_share": b2f(c.Share >= maxShare),
		"cls_nav": hasCls("nav", "navbar", "navigation"), "cls_menu": hasCls("menu", "menubox", "sub-menu", "submenu"),
		"cls_swiper": hasCls("swiper", "swiper-wrapper"), "cls_carousel": hasCls("carousel", "carousel-wrapper"),
		"cls_slider": hasCls("slider", "slideshow"), "cls_banner": hasCls("banner", "banners"),
		"cls_list":    hasCls("list", "list2", "newslist", "article-list", "listcon"),
		"cls_news":    hasCls("news", "news_list", "newslist", "article"),
		"cls_content": hasCls("content", "maincontent", "main-content", "content_item"),
		"cls_friend":  hasCls("friend", "friendlink", "friend-link", "links"),
		"cls_link":    hasCls("link", "links", "friendlink"), "cls_search": hasCls("search", "sousuo", "searchbox"),
		"ext_all": b2f(c.ExtRatio >= 0.9), "date_all": b2f(c.DateRatio >= 0.9), "kw_all": b2f(c.KWRatio >= 0.9),
		"semantic_sum":  c.DateRatio + c.KWRatio + c.YearRatio,
		"semantic_prod": c.DateRatio * c.KWRatio * c.YearRatio,
		"quality_sum":   c.DateRatio + c.KWRatio + c.YearRatio + c.DetailRatio,
		"external_farm": c.ExtRatio * (1 - math.Min(1, (c.DateRatio+c.KWRatio+c.YearRatio)/3)),
		"ctx_landmark":  float64(c.CtxLandmark), "ctx_nav_tok": float64(c.CtxNavTok),
		"ctx_footer_tok": float64(c.CtxFooterTok), "ctx_widget_tok": float64(c.CtxWidgetTok),
		"ctx_heading_len": float64(c.HeadingLen), "ctx_heading_boiler": float64(c.HeadingBoiler),
		"hidden_ancestor": float64(c.HiddenAnc), "dup_ratio": c.DupRatio, "section_ratio": c.SectionRatio,
		"near_pagi": float64(c.NearPagi), "more_link": float64(c.MoreLink),
		"img_item_ratio": c.ImgItemRatio, "short_item_ratio": c.ShortItemRatio,
		"anc_nav": float64(c.AncNav), "anc_header": float64(c.AncHeader), "anc_footer": float64(c.AncFooter),
		"anc_aside": float64(c.AncAside), "anc_article": float64(c.AncArticle), "anc_main": float64(c.AncMain),
		"in_content_region": float64(c.InContent), "role_nav": float64(c.RoleNav), "role_header": float64(c.RoleHeader),
		"role_footer": float64(c.RoleFooter), "role_aside": float64(c.RoleAside), "role_content": float64(c.RoleContent),
		"role_generic": float64(c.RoleGeneric), "entry_legal_ratio": c.LegalRatio,
		"entry_placeholder_ratio": c.Placeholder, "entry_attachment_ratio": c.Attachment,
		"article_related": float64(c.ArticleRelated), "in_article_body": float64(c.InArticleBody),
		"contains_article_body": float64(c.ContainsBody), "in_article_prose": float64(c.InArticlePr),
		"contains_article_prose": float64(c.ContainsPr), "single_row": float64(c.SingleRow),
		"entry_text_len_mean": c.EntryTextMean, "entry_title_len_mean": c.EntryTitleMean,
		"entry_summary_ratio": c.EntrySummary, "bl_score": float64(c.BLScore),
		"prose_ratio": page.ProseRatio, "page_anchors_log": math.Log1p(math.Max(0, float64(page.PageAnchors))),
		"share_over_max":          c.Share / math.Max(1e-9, maxShare),
		"page_article_text_share": page.ArticleTextShare, "page_article_block_hint": float64(page.ArticleBlockHint),
		"page_h1_count": float64(page.H1Count), "page_title_len_log": math.Log1p(math.Max(0, float64(page.TitleLen))),
		"page_pdf_links_log": math.Log1p(math.Max(0, float64(page.PDFLinks))),
		"page_article_nav":   b2f(page.ArticleNav), "page_main_share": page.PageMainShare,
		"page_has_main":          float64(page.PageHasMain),
		"page_main_textlen_log":  math.Log1p(math.Max(0, float64(page.PageMainTextLen))),
		"parent_resid_chars_log": math.Log1p(math.Max(0, float64(c.ParentResidChars))),
		"parent_resid_share":     c.ParentResidShare, "parent_resid_density": c.ParentResidDens,
		"entry_text_max_share": c.EntryMaxShare, "entry_title_cv": c.EntryTitleCV, "root_cand": c.RootCand,
	}
	return vals
}

func b2f(b bool) float64 {
	if b {
		return 1
	}
	return 0
}

func pageVector(page *Analysis, ranked []*Candidate, names []string) []float64 {
	vals := pageNamed(page, ranked)
	out := make([]float64, len(names))
	for i, n := range names {
		out[i] = vals[n]
	}
	return out
}

func pageNamed(page *Analysis, ranked []*Candidate) map[string]float64 {
	cands := page.Candidates
	if ranked == nil {
		ranked = cands
	}
	var rtop *Candidate
	if len(ranked) > 0 {
		rtop = ranked[0]
	}
	stop := topByShare(cands)
	if rtop == nil {
		rtop = &Candidate{}
	}
	if stop == nil {
		stop = &Candidate{}
	}
	g := func(c *Candidate, key string) float64 { return candidateField(c, key) }
	vals := map[string]float64{}
	// Base page_status_vector fields.
	vals["cand_count"] = float64(len(cands))
	vals["page_textlen_log"] = math.Log1p(math.Max(0, float64(page.PageTextLen)))
	vals["page_links_log"] = math.Log1p(math.Max(0, float64(page.PageLinks)))
	vals["page_tables"] = float64(page.PageTables)
	vals["page_inputs"] = float64(page.PageInputs)
	vals["page_forms"] = float64(page.PageForms)
	vals["page_imgs"] = float64(page.PageImgs)
	vals["selects"] = float64(page.Selects)
	vals["prov_labels"] = float64(page.ProvLabels)
	vals["numeric_rows"] = float64(page.NumericRows)
	vals["provclick"] = float64(page.ProvClick)
	vals["yearclick"] = float64(page.YearClick)
	vals["labels"] = float64(page.Labels)
	// top (share-based) fields; page_status_vector's top.
	top := stop
	if anyClick(cands) {
		top = maxByRankValue(cands)
	}
	if top == nil {
		top = &Candidate{}
	}
	vals["top_n"] = float64(top.N)
	vals["top_date"] = top.DateRatio
	vals["top_kw"] = top.KWRatio
	vals["top_year"] = top.YearRatio
	vals["top_detail"] = top.DetailRatio
	vals["top_ext"] = top.ExtRatio
	vals["top_numeric"] = top.NumericRatio
	vals["top_share"] = top.Share
	vals["top_link_density"] = top.LinkDensity
	vals["top_text_density"] = top.TextDensity
	vals["top_depth"] = float64(top.Depth)
	vals["top_is_table"] = b2f(top.IsTable)
	vals["top_loose"] = b2f(top.Loose)
	vals["top_semantic"] = top.DateRatio + top.KWRatio + top.YearRatio

	// r_* keys
	r := func(name, key string) { vals["r_"+name] = g(rtop, key) }
	r("model_score", "model_score")
	r("n", "n")
	r("share", "share")
	r("avg_len", "avg_len")
	r("date", "date")
	r("kw", "kw")
	r("year", "year")
	r("detail", "detail")
	r("ctx_landmark", "ctx_landmark")
	r("ctx_nav_tok", "ctx_nav_tok")
	r("ctx_footer_tok", "ctx_footer_tok")
	r("ctx_widget_tok", "ctx_widget_tok")
	r("dup", "dup")
	r("section", "section")
	r("near_pagi", "near_pagi")
	r("bl", "bl")
	r("has_pagi", "has_pagination")
	r("pos", "pos")
	r("is_table", "is_table")
	r("numeric", "numeric")
	r("link_density", "link_density")
	r("more", "more")
	r("img", "img")
	r("anc_nav", "anc_nav")
	r("anc_header", "anc_header")
	r("anc_footer", "anc_footer")
	r("anc_aside", "anc_aside")
	r("anc_article", "anc_article")
	r("anc_main", "anc_main")
	r("in_content", "in_content")
	r("article_related", "article_related")
	r("legal", "legal")
	r("placeholder", "placeholder")
	r("attachment", "attachment")
	r("role_nav", "role_nav")
	r("role_header", "role_header")
	r("role_footer", "role_footer")
	r("role_aside", "role_aside")
	r("role_content", "role_content")
	r("in_article_body", "in_article_body")
	r("contains_article_body", "contains_article_body")
	r("in_article_prose", "in_article_prose")
	r("contains_article_prose", "contains_article_prose")
	r("single_row", "single_row")
	r("heading_boiler", "heading_boiler")
	r("hidden", "hidden")
	r("entry_max_share", "entry_max_share")
	r("entry_title_cv", "entry_title_cv")
	r("root_cand", "root_cand")
	r("parent_resid_share", "parent_resid_share")
	r("parent_resid_density", "parent_resid_density")
	vals["r_n"] = math.Log1p(g(rtop, "n"))
	// s_* keys
	s := func(name, key string) { vals["s_"+name] = g(stop, key) }
	s("model_score", "model_score")
	s("avg_len", "avg_len")
	s("ctx_nav_tok", "ctx_nav_tok")
	s("ctx_footer_tok", "ctx_footer_tok")
	s("dup", "dup")
	s("section", "section")
	s("near_pagi", "near_pagi")
	vals["s_is_rank_top"] = b2f(rtop == stop)

	shares := make([]float64, 0, len(cands))
	for _, c := range cands {
		shares = append(shares, c.Share)
	}
	vals["prose_ratio"] = page.ProseRatio
	vals["prose_chars_log"] = math.Log1p(math.Max(0, float64(page.ProseChars)))
	vals["page_anchors_log"] = math.Log1p(math.Max(0, float64(page.PageAnchors)))
	vals["max_share"] = maxSlice(shares)
	vals["n_share15"] = float64(count(shares, func(x float64) bool { return x >= 0.15 }))
	vals["n_ge5"] = float64(countCands(cands, func(c *Candidate) bool { return c.N >= 5 }))
	second := 0.0
	if len(ranked) > 1 {
		second = g(ranked[1], "model_score")
	}
	vals["score_gap"] = g(rtop, "model_score") - second
	vals["top_score_x_share"] = g(rtop, "model_score") * g(rtop, "share")
	vals["article_text_chars_log"] = math.Log1p(math.Max(0, float64(page.ArticleTextChars)))
	vals["article_text_share"] = page.ArticleTextShare
	vals["article_link_density"] = page.ArticleLinkDensity
	if vals["article_link_density"] == 0 {
		vals["article_link_density"] = 1
	}
	vals["article_block_hint"] = float64(page.ArticleBlockHint)
	vals["article_prose_chars_log"] = math.Log1p(math.Max(0, float64(page.ArticleProseChars)))
	vals["article_prose_share"] = page.ArticleProseShare
	vals["article_prose_density"] = page.ArticleProseDensity
	vals["article_prose_x_top_inv"] = page.ArticleProseShare * (1 - math.Min(1, g(rtop, "share")))
	vals["article_text_x_top_inv"] = page.ArticleTextShare * (1 - math.Min(1, g(rtop, "share")))
	vals["n_single_row"] = float64(countCands(cands, func(c *Candidate) bool { return c.SingleRow == 1 }))
	vals["max_single_row_share"] = maxSingleRowShare(cands)
	vals["n_short"] = float64(countCands(cands, func(c *Candidate) bool { return c.N > 0 && c.N <= 3 }))
	for k, v := range shortSummary(cands) {
		vals[k] = v
	}
	for k, v := range heurSummary(cands) {
		vals[k] = v
	}
	for k, v := range titleSummary(page) {
		vals[k] = v
	}
	for k, v := range singleRowSummary(cands) {
		vals[k] = v
	}
	vals["h1_count"] = float64(page.H1Count)
	vals["h1_len_log"] = math.Log1p(math.Max(0, float64(page.H1Len)))
	vals["title_len_log"] = math.Log1p(math.Max(0, float64(page.TitleLen)))
	vals["pdf_links_log"] = math.Log1p(math.Max(0, float64(page.PDFLinks)))
	vals["attachment_links_log"] = math.Log1p(math.Max(0, float64(page.AttachmentLinks)))
	vals["article_nav"] = b2f(page.ArticleNav)
	vals["page_main_share"] = page.PageMainShare
	vals["page_has_main"] = float64(page.PageHasMain)
	vals["page_main_textlen_log"] = math.Log1p(math.Max(0, float64(page.PageMainTextLen)))
	vals["article_meta"] = float64(page.ArticleMeta)
	vals["article_meta_count"] = float64(page.ArticleMetaCount)
	vals["parent_resid_chars_log"] = math.Log1p(math.Max(0, g(rtop, "parent_resid_chars")))
	url := page.PageURL
	vals["url_info_path"] = b2f(strings.Contains(url, "/info/"))
	vals["url_sysnd_path"] = b2f(strings.Contains(url, "/sys-nd/"))
	vals["url_article_path"] = b2f(strings.Contains(url, "/info/") || strings.Contains(url, "/sys-nd/") || strings.Contains(url, "/article/") || strings.Contains(url, "/detail/"))
	vals["n_strong"] = float64(countCands(cands, func(c *Candidate) bool { return c.Score >= 15 }))
	vals["top_second_ratio"] = g(rtop, "score") / math.Max(1, secondScore(ranked))
	vals["top_dup_count"] = float64(countCands(cands, func(c *Candidate) bool { return c.Selector == rtop.Selector }))
	vals["top_dup_share"] = vals["top_dup_count"] / math.Max(1, float64(len(cands)))
	for k, v := range layoutFeatures(cands, rtop, page.PageCarousels) {
		vals[k] = v
	}
	return vals
}

func candidateField(c *Candidate, key string) float64 {
	if c == nil {
		return 0
	}
	switch key {
	case "model_score":
		return c.ModelScore
	case "n":
		return float64(c.N)
	case "share":
		return c.Share
	case "avg_len":
		return c.AvgLen
	case "date":
		return c.DateRatio
	case "kw":
		return c.KWRatio
	case "year":
		return c.YearRatio
	case "detail":
		return c.DetailRatio
	case "ctx_landmark":
		return float64(c.CtxLandmark)
	case "ctx_nav_tok":
		return float64(c.CtxNavTok)
	case "ctx_footer_tok":
		return float64(c.CtxFooterTok)
	case "ctx_widget_tok":
		return float64(c.CtxWidgetTok)
	case "dup":
		return c.DupRatio
	case "section":
		return c.SectionRatio
	case "near_pagi":
		return float64(c.NearPagi)
	case "bl":
		return float64(c.BLScore)
	case "has_pagination":
		return b2f(c.HasPagination)
	case "pos":
		return c.Pos
	case "is_table":
		return b2f(c.IsTable)
	case "numeric":
		return c.NumericRatio
	case "link_density":
		return c.LinkDensity
	case "more":
		return float64(c.MoreLink)
	case "img":
		return c.ImgItemRatio
	case "anc_nav":
		return float64(c.AncNav)
	case "anc_header":
		return float64(c.AncHeader)
	case "anc_footer":
		return float64(c.AncFooter)
	case "anc_aside":
		return float64(c.AncAside)
	case "anc_article":
		return float64(c.AncArticle)
	case "anc_main":
		return float64(c.AncMain)
	case "in_content":
		return float64(c.InContent)
	case "article_related":
		return float64(c.ArticleRelated)
	case "legal":
		return c.LegalRatio
	case "placeholder":
		return c.Placeholder
	case "attachment":
		return c.Attachment
	case "role_nav":
		return float64(c.RoleNav)
	case "role_header":
		return float64(c.RoleHeader)
	case "role_footer":
		return float64(c.RoleFooter)
	case "role_aside":
		return float64(c.RoleAside)
	case "role_content":
		return float64(c.RoleContent)
	case "in_article_body":
		return float64(c.InArticleBody)
	case "contains_article_body":
		return float64(c.ContainsBody)
	case "in_article_prose":
		return float64(c.InArticlePr)
	case "contains_article_prose":
		return float64(c.ContainsPr)
	case "single_row":
		return float64(c.SingleRow)
	case "heading_boiler":
		return float64(c.HeadingBoiler)
	case "hidden":
		return float64(c.HiddenAnc)
	case "entry_max_share":
		return c.EntryMaxShare
	case "entry_title_cv":
		return c.EntryTitleCV
	case "root_cand":
		return c.RootCand
	case "parent_resid_chars":
		return float64(c.ParentResidChars)
	case "parent_resid_share":
		return c.ParentResidShare
	case "parent_resid_density":
		return c.ParentResidDens
	case "score":
		return c.Score
	case "selector":
		return 0
	}
	return 0
}

func topByShare(cands []*Candidate) *Candidate {
	var best *Candidate
	for _, c := range cands {
		if best == nil || c.Share > best.Share || (c.Share == best.Share && float64(c.N) > float64(best.N)) {
			best = c
		}
	}
	return best
}

func anyClick(cands []*Candidate) bool {
	for _, c := range cands {
		if c.LinkMode == "click" {
			return true
		}
	}
	return false
}

func maxByRankValue(cands []*Candidate) *Candidate {
	var best *Candidate
	for _, c := range cands {
		if best == nil || c.ModelScore > best.ModelScore ||
			(c.ModelScore == best.ModelScore && (float64(c.N) > float64(best.N) || (float64(c.N) == float64(best.N) && c.Share > best.Share))) {
			best = c
		}
	}
	return best
}

func maxSlice(xs []float64) float64 {
	m := 0.0
	for _, x := range xs {
		if x > m {
			m = x
		}
	}
	return m
}

func count(xs []float64, f func(float64) bool) int {
	n := 0
	for _, x := range xs {
		if f(x) {
			n++
		}
	}
	return n
}
func countCands(xs []*Candidate, f func(*Candidate) bool) int {
	n := 0
	for _, x := range xs {
		if f(x) {
			n++
		}
	}
	return n
}

func maxSingleRowShare(cands []*Candidate) float64 {
	m := 0.0
	for _, c := range cands {
		if c.SingleRow == 1 && c.Share > m {
			m = c.Share
		}
	}
	return m
}

func secondScore(ranked []*Candidate) float64 {
	if len(ranked) < 2 {
		return 0
	}
	return ranked[1].Score
}

func shortSummary(cands []*Candidate) map[string]float64 {
	out := map[string]float64{
		"short_max_score": 0, "short_max_n": 0, "short_max_share": 0, "short_max_date": 0,
		"short_max_detail": 0, "short_max_kw": 0, "short_max_text": 0, "short_max_single": 0, "short_max_heading": 0,
	}
	var top *Candidate
	for _, c := range cands {
		if c.N <= 0 || c.N > 3 {
			continue
		}
		if top == nil || c.ModelScore > top.ModelScore || (c.ModelScore == top.ModelScore && (float64(c.N) > float64(top.N) || (float64(c.N) == float64(top.N) && c.Share > top.Share))) {
			top = c
		}
	}
	if top == nil {
		return out
	}
	out["short_max_score"] = top.ModelScore
	out["short_max_n"] = float64(top.N)
	out["short_max_share"] = top.Share
	out["short_max_date"] = top.DateRatio
	out["short_max_detail"] = top.DetailRatio
	out["short_max_kw"] = top.KWRatio
	out["short_max_text"] = top.EntryTextMean
	out["short_max_single"] = float64(top.SingleRow)
	out["short_max_heading"] = float64(top.HeadingBoiler)
	return out
}

func heurSummary(cands []*Candidate) map[string]float64 {
	out := map[string]float64{}
	var top *Candidate
	for _, c := range cands {
		if top == nil || c.Score > top.Score || (c.Score == top.Score && c.Share > top.Share) {
			top = c
		}
	}
	if top == nil {
		return out
	}
	out["heur_max_score"] = top.Score
	out["heur_max_n"] = float64(top.N)
	out["heur_max_date"] = top.DateRatio
	out["heur_max_detail"] = top.DetailRatio
	out["heur_max_kw"] = top.KWRatio
	out["heur_max_share"] = top.Share
	out["heur_max_text"] = top.EntryTextMean
	out["heur_max_related"] = float64(top.ArticleRelated)
	out["heur_max_nav"] = float64(top.CtxNavTok)
	out["heur_max_heading"] = float64(top.HeadingBoiler)
	return out
}

func titleSummary(page *Analysis) map[string]float64 {
	title, h1 := page.TitleText, page.H1Text
	return map[string]float64{
		"title_year":         b2f(titleYearRE.MatchString(title)),
		"title_article_like": b2f(titleArticleRE.MatchString(title)),
		"h1_article_like":    b2f(titleArticleRE.MatchString(h1)),
	}
}

func singleRowSummary(cands []*Candidate) map[string]float64 {
	var sig []*Candidate
	for _, c := range cands {
		if c.SingleRow == 1 && c.DateRatio >= 0.8 && c.DetailRatio >= 0.8 &&
			c.ArticleRelated == 0 && c.CtxNavTok == 0 && c.InArticlePr == 0 && c.HeadingBoiler == 0 {
			sig = append(sig, c)
		}
	}
	out := map[string]float64{"single_row_signal": 0, "single_row_signal_count": float64(len(sig)), "single_row_signal_text": 0}
	if len(sig) == 0 {
		return out
	}
	var top *Candidate
	for _, c := range sig {
		if top == nil || c.Score > top.Score {
			top = c
		}
	}
	out["single_row_signal"] = 1
	out["single_row_signal_text"] = top.EntryTextMean
	return out
}

func layoutFeatures(cands []*Candidate, rtop *Candidate, carousels int) map[string]float64 {
	out := map[string]float64{
		"par_blocks": 0, "par_big": 0, "par_dated": 0, "par_dominance": 0, "par_second_ratio": 0,
		"par_same_tpl": 0, "par_hhi": 0, "par_icon": 0, "par_pagi": 0, "par_more": 0, "top_in_par": 0,
		"page_carousels": float64(carousels),
	}
	parallel := parallelBlocks(cands)
	blocks := make([]*Candidate, 0)
	for _, c := range parallel {
		if isContentBlock(c) {
			blocks = append(blocks, c)
		}
	}
	out["par_blocks"] = float64(len(blocks))
	out["par_icon"] = float64(countCands(parallel, func(c *Candidate) bool {
		return !isChrome(c) && c.N >= 3 && c.Share >= 0.01 && c.ImgItemRatio >= 0.6 && c.ShortItemRatio >= 0.6
	}))
	if len(blocks) == 0 {
		return out
	}
	byRank := map[int]*Candidate{}
	for _, c := range cands {
		byRank[c.RawRank] = c
	}
	var chosen *Candidate
	for _, b := range blocks {
		if b == rtop {
			chosen = b
			break
		}
	}
	if chosen == nil {
		for _, b := range blocks {
			if encloses(b, rtop, byRank) {
				chosen = b
				break
			}
		}
	}
	if chosen == nil {
		for _, b := range blocks {
			if encloses(rtop, b, byRank) {
				chosen = b
				break
			}
		}
	}
	shares := make([]float64, 0, len(blocks))
	for _, b := range blocks {
		shares = append(shares, b.Share)
	}
	total := 0.0
	for _, s := range shares {
		total += s
	}
	if total == 0 {
		total = 1
	}
	out["par_big"] = float64(countCands(blocks, func(c *Candidate) bool { return c.N >= 5 }))
	out["par_dated"] = float64(countCands(blocks, func(c *Candidate) bool { return c.DateRatio >= 0.5 }))
	out["par_pagi"] = float64(countCands(blocks, func(c *Candidate) bool { return c.NearPagi == 1 || c.HasPagination }))
	out["par_more"] = float64(countCands(blocks, func(c *Candidate) bool { return c.MoreLink == 1 }))
	for _, s := range shares {
		out["par_hhi"] += math.Pow(s/total, 2)
	}
	out["top_in_par"] = b2f(chosen == rtop)
	if chosen != nil {
		mine := chosen.Share
		var others []float64
		for _, b := range blocks {
			if b != chosen {
				others = append(others, b.Share)
			}
		}
		out["par_dominance"] = mine / total
		if len(others) == 0 {
			out["par_second_ratio"] = 5
		} else {
			out["par_second_ratio"] = math.Min(5, mine/maxSlice(others))
		}
		out["par_same_tpl"] = float64(countCands(blocks, func(b *Candidate) bool { return b != chosen && b.TemplateSig == chosen.TemplateSig }))
	}
	return out
}

func parallelBlocks(cands []*Candidate) []*Candidate {
	byRank := map[int]*Candidate{}
	for _, c := range cands {
		byRank[c.RawRank] = c
	}
	sorted := append([]*Candidate(nil), cands...)
	sort.SliceStable(sorted, func(i, j int) bool { return sorted[i].N > sorted[j].N })
	kept := []*Candidate{}
	for _, c := range sorted {
		wrap := false
		for _, k := range kept {
			if encloses(k, c, byRank) || encloses(c, k, byRank) {
				wrap = true
				break
			}
		}
		if !wrap {
			kept = append(kept, c)
		}
	}
	return kept
}

func encloses(a, b *Candidate, byRank map[int]*Candidate) bool {
	if a == nil || b == nil {
		return false
	}
	if a.ElIdx == b.ElIdx {
		return true
	}
	p := b.ParentCand
	for i := 0; i < 64; i++ {
		if p < 0 {
			return false
		}
		if p == a.RawRank {
			return true
		}
		nxt, ok := byRank[p]
		if !ok {
			return false
		}
		p = nxt.ParentCand
	}
	return false
}

func isFriendLinks(c *Candidate) bool {
	return c.ExtRatio >= 0.9 && c.DateRatio < 0.5 && c.AvgLen <= 10
}

func isContentBlock(c *Candidate) bool {
	if c.N < 3 || c.Share < 0.01 {
		return false
	}
	if isFriendLinks(c) || c.NavRatio > 0.5 {
		return false
	}
	dated := c.DateRatio >= 0.5
	kw := c.KWRatio >= 0.5
	return dated || (kw && c.AvgLen >= 10) || c.AvgLen >= 14
}

func isChrome(c *Candidate) bool { return c.CtxLandmark == 1 || c.CtxFooterTok >= 2 }
