package main

import (
	"fmt"
	"math/rand"
	"os"
	"runtime"
	"time"

	listextract "github.com/isesword/Listract/go"
)

func load(path string) *listextract.Ensemble {
	t := time.Now()
	m, err := listextract.LoadJSON(path)
	if err != nil {
		panic(err)
	}
	fmt.Printf("load %s: %.1fms trees=%d features=%d\n", path, float64(time.Since(t).Microseconds())/1000, len(m.Trees), len(m.FeatureNames))
	return m
}

func bench(m *listextract.Ensemble, n int) {
	x := make([]float64, len(m.FeatureNames))
	for i := range x {
		x[i] = rand.Float64()
	}
	t := time.Now()
	for i := 0; i < n; i++ {
		if _, err := m.Score(x); err != nil {
			panic(err)
		}
	}
	fmt.Printf("score %d vectors: %.1fns/op\n", n, float64(time.Since(t).Nanoseconds())/float64(n))
}

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "usage: bench ranker_v4.json page_status_v4.json")
		os.Exit(2)
	}
	r := load(os.Args[1])
	p := load(os.Args[2])
	var ms runtime.MemStats
	runtime.ReadMemStats(&ms)
	fmt.Printf("alloc after load: %.1fMB\n", float64(ms.Alloc)/1e6)
	bench(r, 100000)
	bench(p, 100000)
}
