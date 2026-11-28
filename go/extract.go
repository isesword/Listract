package listextract

import (
	"math"
	"strings"
)

const (
	StatusList   = "list"
	StatusNoList = "no_list"
	ContainerW   = 0.75
	AutoListMin  = 0.60
	AutoNoMax    = 0.20
)

type Production struct {
	Action     string   `json:"action"`
	Queue      string   `json:"queue"`
	Reasons    []string `json:"reasons"`
	AutoStatus string   `json:"auto_status"`
	ListProb   float64  `json:"list_prob"`
}

type Extraction struct {
	Status      string             `json:"status"`
	PageStatus  string             `json:"page_status"`
	PageProbs   map[string]float64 `json:"page_probs"`
	ListProb    float64            `json:"list_prob"`
	TopProb     float64            `json:"top_prob"`
	Threshold   float64            `json:"threshold"`
	Confidence  string             `json:"confidence"`
	Reason      string             `json:"reason"`
	URL         string             `json:"url"`
	Main        *Candidate         `json:"main"`
	Entries     []Entry            `json:"entries"`
	Candidates  []*Candidate       `json:"candidates"`
	Production  Production         `json:"production"`
	InputHealth []string           `json:"input_health"`
	Page        *Analysis          `json:"page,omitempty"`
}

func (e *Extractor) SelectContainer(ranked []*Candidate) *Candidate {
	var best *Candidate
	bestBlend := -1.0
	for _, c := range ranked {
		if len(c.Entries) == 0 && len(c.Samples) == 0 {
			continue
		}
		h := math.Min(1, math.Max(0, c.Score/20.0))
		blend := ContainerW*c.ModelScore + (1-ContainerW)*h
		if blend > bestBlend {
			best, bestBlend = c, blend
		}
	}
	return best
}

func (e *Extractor) ExtractHTML(raw, pageURL string, click map[string]*ClickLink) (*Extraction, error) {
	a, err := AnalyzeHTML(raw, pageURL, click)
	if err != nil {
		return nil, err
	}
	return e.ExtractAnalysis(a, pageURL), nil
}

func (e *Extractor) ExtractAnalysis(a *Analysis, pageURL string) *Extraction {
	ranked, err := e.Rank(a)
	out := &Extraction{Status: StatusNoList, PageStatus: StatusNoList, PageProbs: map[string]float64{}, Threshold: e.Threshold, URL: pageURL, Page: a}
	if err != nil {
		out.Reason = err.Error()
		return out
	}
	if len(ranked) > 10 {
		out.Candidates = append([]*Candidate(nil), ranked[:10]...)
	} else {
		out.Candidates = append([]*Candidate(nil), ranked...)
	}
	if len(ranked) == 0 {
		out.Reason = "未找到结构候选"
		out.Production = productionDecision(out)
		out.InputHealth = inputHealth(out)
		return out
	}
	d, err := e.Status(a, ranked)
	if err != nil {
		out.Reason = err.Error()
		return out
	}
	out.PageStatus = d.Status
	out.PageProbs = d.PageProbs
	out.ListProb = d.ListProb
	out.TopProb = d.TopProb
	var main *Candidate
	if d.Status == StatusList {
		main = e.SelectContainer(ranked)
	}
	var entries []Entry
	if main != nil {
		src := main.Entries
		if len(src) == 0 {
			src = main.Samples
		}
		entries = cleanEntries(src, pageURL)
	}
	if d.Status == StatusList && main == nil {
		out.Status = StatusNoList
		out.Reason = "页面模型判为列表，但无可提取条目的结构容器"
	} else if d.Status == StatusList {
		out.Status = StatusList
		out.Reason = "页面主内容是列表；容器由候选模型 + 结构分选出"
	} else {
		out.Status = StatusNoList
		entries = nil
		out.Reason = "页面主内容不是列表（文章/导航/页脚/筛选/空栏目等）"
	}
	out.Main = main
	out.Entries = entries
	out.Confidence = confidence(out.Status, out.ListProb, out.TopProb)
	out.Production = productionDecision(out)
	out.InputHealth = inputHealth(out)
	return out
}

func confidence(status string, listProb, topProb float64) string {
	if status != StatusList {
		return "none"
	}
	if listProb >= 0.85 && topProb >= 0.5 {
		return "high"
	}
	return "medium"
}

func cleanEntries(entries []Entry, pageURL string) []Entry {
	out := make([]Entry, 0, len(entries))
	seen := map[string]bool{}
	for _, e := range entries {
		url := strings.TrimSpace(e.URL)
		title := cleanTitle(e.Title)
		if runeLen(title) < 2 {
			continue
		}
		if url == "" {
			if e.LinkMode != "text" || seen[title] {
				continue
			}
			seen[title] = true
			out = append(out, Entry{Title: title, Date: e.Date, Year: e.Year, KW: e.KW, Detail: e.Detail, LinkMode: "text", LinkStatus: "no_href"})
			continue
		}
		url = canonicalizeURL(pageURL, url)
		url = restoreUnicodePath(url)
		if url == "" || seen[url] {
			continue
		}
		seen[url] = true
		out = append(out, Entry{Title: title, URL: url, Date: e.Date, Year: e.Year, KW: e.KW, Detail: e.Detail, External: e.External, LinkMode: e.LinkMode, LinkStatus: e.LinkStatus})
	}
	return out
}

func productionDecision(r *Extraction) Production {
	prob := r.ListProb
	var reasons []string
	if r.Status == StatusList {
		if len(r.Entries) == 0 {
			reasons = append(reasons, "list_without_entries")
		}
		if prob < AutoListMin {
			reasons = append(reasons, "low_list_confidence")
		}
		for _, e := range r.Entries {
			if e.LinkStatus == "no_href" {
				reasons = append(reasons, "has_text_only_entry")
				break
			}
		}
		if len(reasons) > 0 {
			return Production{Action: "review", Queue: "review", Reasons: reasons, AutoStatus: r.Status, ListProb: round4(prob)}
		}
		return Production{Action: "fast_list", Queue: "fast", Reasons: []string{}, AutoStatus: r.Status, ListProb: round4(prob)}
	}
	if prob > AutoNoMax {
		return Production{Action: "review", Queue: "review", Reasons: []string{"no_list_above_auto_no_band"}, AutoStatus: r.Status, ListProb: round4(prob)}
	}
	return Production{Action: "slow_no", Queue: "slow", Reasons: []string{"no_list_retry_not_delete"}, AutoStatus: r.Status, ListProb: round4(prob)}
}

func inputHealth(r *Extraction) []string {
	flags := []string{}
	if len(r.Candidates) == 0 {
		flags = append(flags, "no_structural_candidates")
	}
	for _, e := range r.Entries {
		if e.LinkStatus == "no_href" {
			flags = append(flags, "text_only_entries_no_href")
			break
		}
	}
	if r.URL == "" {
		flags = append(flags, "missing_page_url")
	}
	return flags
}
