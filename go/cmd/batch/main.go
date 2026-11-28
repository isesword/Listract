package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"

	listextract "github.com/isesword/Listract/go"
)

type pageRow struct {
	PageID  int    `json:"page_id"`
	DOMPath string `json:"dom_path"`
	URL     string `json:"url"`
}

func main() {
	var modelDir, inputPath string
	switch len(os.Args) {
	case 2:
		inputPath = os.Args[1]
	case 3:
		modelDir, inputPath = os.Args[1], os.Args[2]
	default:
		fmt.Fprintln(os.Stderr, "usage: batch [model_dir] candidates.jsonl")
		os.Exit(2)
	}
	ext, err := listextract.LoadExtractor(modelDir)
	if err != nil {
		panic(err)
	}
	f, err := os.Open(inputPath)
	if err != nil {
		panic(err)
	}
	defer f.Close()
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 1<<20), 1<<24)
	out := bufio.NewWriter(os.Stdout)
	defer out.Flush()
	for sc.Scan() {
		var p pageRow
		if err := json.Unmarshal(sc.Bytes(), &p); err != nil {
			continue
		}
		raw, err := os.ReadFile(p.DOMPath)
		if err != nil {
			b, _ := json.Marshal(map[string]any{"page_id": p.PageID, "error": err.Error()})
			out.Write(b)
			out.WriteByte('\n')
			continue
		}
		r, err := ext.ExtractHTML(string(raw), p.URL, nil)
		if err != nil {
			b, _ := json.Marshal(map[string]any{"page_id": p.PageID, "error": err.Error()})
			out.Write(b)
			out.WriteByte('\n')
			continue
		}
		row := map[string]any{"page_id": p.PageID, "status": r.Status, "page_status": r.PageStatus,
			"list_prob": r.ListProb, "top_prob": r.TopProb, "entries": len(r.Entries),
			"production": r.Production.Action, "candidates": len(r.Candidates), "candidate_total": len(r.Page.Candidates), "entry_list": r.Entries}
		if r.Main != nil {
			row["main_selector"] = r.Main.Selector
			row["main_n"] = r.Main.N
			row["main_model"] = r.Main.ModelScore
		}
		b, _ := json.Marshal(row)
		out.Write(b)
		out.WriteByte('\n')
	}
	if err := sc.Err(); err != nil {
		panic(err)
	}
}
