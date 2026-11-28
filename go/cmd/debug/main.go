package main

import (
	"encoding/json"
	"fmt"
	"os"

	listextract "github.com/isesword/Listract/go"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "usage: debug page.html page_url")
		os.Exit(2)
	}
	raw, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	doc, err := listextract.ParseHTML(string(raw))
	if err != nil {
		panic(err)
	}
	a := listextract.AnalyzeHTMLDoc(doc, os.Args[2], nil)
	out := map[string]any{"page_textlen": a.PageTextLen, "candidates": len(a.Candidates)}
	for i, c := range a.Candidates {
		if i >= 10 {
			break
		}
		out[fmt.Sprintf("c%d", i)] = map[string]any{"selector": c.Selector, "n": c.N, "score": c.Score, "share": c.Share, "tag": c.Tag, "el_idx": c.ElIdx, "raw": c.RawRank, "parent": c.ParentCand, "resid": c.ParentResidChars, "resid_share": c.ParentResidShare, "resid_density": c.ParentResidDens, "pos": c.Pos}
	}
	b, _ := json.MarshalIndent(out, "", "  ")
	fmt.Println(string(b))
}
