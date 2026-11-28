package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"math"
	"os"

	listextract "github.com/isesword/Listract/go"
)

type row struct {
	PageID int       `json:"page_id"`
	X      []float64 `json:"x"`
	Prob   float64   `json:"prob"`
	Status string    `json:"status"`
}

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "usage: verify page_status_v4.json vectors.jsonl")
		os.Exit(2)
	}
	model, err := listextract.LoadJSON(os.Args[1])
	if err != nil {
		panic(err)
	}
	f, err := os.Open(os.Args[2])
	if err != nil {
		panic(err)
	}
	defer f.Close()
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 1024), 1024*1024)
	maxDiff, n, bad := 0.0, 0, 0
	for sc.Scan() {
		var r row
		if err := json.Unmarshal(sc.Bytes(), &r); err != nil {
			panic(err)
		}
		got, err := model.Score(r.X)
		if err != nil {
			panic(err)
		}
		d := math.Abs(got - r.Prob)
		if d > maxDiff {
			maxDiff = d
		}
		if d > 1e-12 {
			bad++
			fmt.Printf("page %d: python=%.12f go=%.12f diff=%.12g\n", r.PageID, r.Prob, got, d)
		}
		n++
	}
	if err := sc.Err(); err != nil {
		panic(err)
	}
	fmt.Printf("checked=%d bad=%d max|go-python|=%.12f\n", n, bad, maxDiff)
	if bad > 0 {
		os.Exit(1)
	}
}
