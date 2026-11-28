package main

import (
	"encoding/json"
	"fmt"
	"os"

	listextract "github.com/isesword/Listract/go"
)

func main() {
	var modelDir, pagePath, pageURL string
	switch len(os.Args) {
	case 3:
		pagePath, pageURL = os.Args[1], os.Args[2]
	case 4:
		modelDir, pagePath, pageURL = os.Args[1], os.Args[2], os.Args[3]
	default:
		fmt.Fprintln(os.Stderr, "usage: extract [model_dir] page.html page_url")
		os.Exit(2)
	}
	raw, err := os.ReadFile(pagePath)
	if err != nil {
		panic(err)
	}
	ext, err := listextract.LoadExtractor(modelDir)
	if err != nil {
		panic(err)
	}
	r, err := ext.ExtractHTML(string(raw), pageURL, nil)
	if err != nil {
		panic(err)
	}
	out := map[string]any{
		"status": r.Status, "page_status": r.PageStatus,
		"list_prob": r.ListProb, "top_prob": r.TopProb,
		"threshold": r.Threshold, "production": r.Production,
		"entries": len(r.Entries), "candidates": len(r.Candidates),
		"input_health": r.InputHealth, "entry_list": r.Entries,
	}
	if r.Main != nil {
		out["main"] = map[string]any{"selector": r.Main.Selector, "n": r.Main.N, "model_score": r.Main.ModelScore, "score": r.Main.Score}
	}
	b, _ := json.MarshalIndent(out, "", "  ")
	fmt.Println(string(b))
}
