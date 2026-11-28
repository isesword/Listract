package main

import (
	"encoding/json"
	"fmt"
	"os"

	listextract "github.com/isesword/Listract/go"
)

func main() {
	if len(os.Args) != 5 {
		fmt.Fprintln(os.Stderr, "usage: features model_dir page.html page_url selector")
		os.Exit(2)
	}
	raw, err := os.ReadFile(os.Args[2])
	if err != nil {
		panic(err)
	}
	ext, err := listextract.LoadExtractor(os.Args[1])
	if err != nil {
		panic(err)
	}
	a, err := listextract.AnalyzeHTML(string(raw), os.Args[3], nil)
	if err != nil {
		panic(err)
	}
	ranked, err := ext.Rank(a)
	if err != nil {
		panic(err)
	}
	var chosen *listextract.Candidate
	for _, c := range ranked {
		if c.Selector == os.Args[4] {
			chosen = c
			break
		}
	}
	if chosen == nil {
		fmt.Fprintln(os.Stderr, "selector not found")
		os.Exit(1)
	}
	out := map[string]any{
		"candidate":   listextract.CandidateFeatureMap(chosen, a),
		"page":        listextract.PageFeatureMap(a, ranked),
		"top":         ranked[0].Selector,
		"model_score": chosen.ModelScore,
	}
	b, _ := json.MarshalIndent(out, "", "  ")
	fmt.Println(string(b))
}
