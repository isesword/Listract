package listextract

// AnalyzeHTMLDoc runs candidate generation on an already parsed document.
func AnalyzeHTMLDoc(doc *Document, baseURL string, clickLinks map[string]*ClickLink) *Analysis {
	return analyzeHTML(doc.Root, baseURL, clickLinks, 30)
}

// AnalyzeHTML parses raw HTML and runs candidate generation.
func AnalyzeHTML(raw, baseURL string, clickLinks map[string]*ClickLink) (*Analysis, error) {
	doc, err := ParseHTML(raw)
	if err != nil {
		return nil, err
	}
	return AnalyzeHTMLDoc(doc, baseURL, clickLinks), nil
}

// CandidateFeatureMap exposes named candidate features for parity debugging.
func CandidateFeatureMap(c *Candidate, page *Analysis) map[string]float64 {
	return candidateNamed(c, page)
}

// PageFeatureMap exposes named page features for parity debugging.
func PageFeatureMap(page *Analysis, ranked []*Candidate) map[string]float64 {
	return pageNamed(page, ranked)
}
