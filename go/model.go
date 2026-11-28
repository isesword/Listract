// Package listextract loads the shared JSON tree-ensemble model and scores
// feature vectors. It is deliberately independent of Python: the same
// ranker_v4.json / page_status_v4.json files are read by both runtimes.
package listextract

import (
	"encoding/json"
	"fmt"
	"io/fs"
	"os"
)

// Node is one tree node. A leaf has F == -1 and P holds class probabilities.
type Node struct {
	F  int32
	T  float64
	L  int32
	R  int32
	P  []float64
	P1 float64
}

// Ensemble is a random-forest exported as nested JSON arrays.
type Ensemble struct {
	Version      string
	FeatureNames []string
	Classes      []int
	Trees        [][]Node
}

type rawNode struct {
	F *int      `json:"f"`
	T float64   `json:"t"`
	L int       `json:"l"`
	R int       `json:"r"`
	P []float64 `json:"p"`
}

type rawModel struct {
	Version      string      `json:"version"`
	FeatureNames []string    `json:"feature_names"`
	Classes      []int       `json:"classes"`
	Trees        [][]rawNode `json:"trees"`
}

// LoadJSON reads a model file. No third-party dependency is used.
func LoadJSON(path string) (*Ensemble, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	return parseModelJSON(b)
}

// LoadJSONFS reads a model file from a filesystem, including go:embed data.
func LoadJSONFS(fsys fs.FS, name string) (*Ensemble, error) {
	b, err := fs.ReadFile(fsys, name)
	if err != nil {
		return nil, err
	}
	return parseModelJSON(b)
}

func parseModelJSON(b []byte) (*Ensemble, error) {
	var m rawModel
	if err := json.Unmarshal(b, &m); err != nil {
		return nil, err
	}
	e := &Ensemble{Version: m.Version, FeatureNames: m.FeatureNames, Classes: m.Classes}
	e.Trees = make([][]Node, len(m.Trees))
	for i, t := range m.Trees {
		nodes := make([]Node, len(t))
		for j, n := range t {
			if n.F == nil {
				p := make([]float64, len(n.P))
				copy(p, n.P)
				p1 := 0.0
				if len(n.P) > 1 {
					p1 = n.P[1]
				}
				nodes[j] = Node{F: -1, P: p, P1: p1}
			} else {
				nodes[j] = Node{F: int32(*n.F), T: n.T, L: int32(n.L), R: int32(n.R)}
			}
		}
		e.Trees[i] = nodes
	}
	return e, nil
}

// Prob returns normalized class probabilities, matching Python's
// TreeEnsemble.predict_proba.
func (e *Ensemble) Prob(x []float64) ([]float64, error) {
	if len(x) != len(e.FeatureNames) {
		return nil, fmt.Errorf("feature length %d != model %d", len(x), len(e.FeatureNames))
	}
	nClasses := len(e.Classes)
	sums := make([]float64, nClasses)
	for _, tree := range e.Trees {
		i := int32(0)
		for {
			n := &tree[i]
			if n.F < 0 {
				for k := 0; k < nClasses && k < len(n.P); k++ {
					sums[k] += n.P[k]
				}
				break
			}
			if x[n.F] <= n.T {
				i = n.L
			} else {
				i = n.R
			}
		}
	}
	total := 0.0
	for _, v := range sums {
		total += v
	}
	if total == 0 {
		total = 1
	}
	for k := range sums {
		sums[k] /= total
	}
	return sums, nil
}

// Score returns P(class == 1). The two-class path avoids per-call
// allocations; tree traversal is the only work.
func (e *Ensemble) Score(x []float64) (float64, error) {
	if len(x) != len(e.FeatureNames) {
		return 0, fmt.Errorf("feature length %d != model %d", len(x), len(e.FeatureNames))
	}
	if len(e.Classes) == 2 && e.Classes[0] == 0 && e.Classes[1] == 1 {
		sum0, sum1 := 0.0, 0.0
		for _, tree := range e.Trees {
			i := int32(0)
			for {
				n := &tree[i]
				if n.F < 0 {
					sum1 += n.P1
					if len(n.P) > 0 {
						sum0 += n.P[0]
					}
					break
				}
				if x[n.F] <= n.T {
					i = n.L
				} else {
					i = n.R
				}
			}
		}
		total := sum0 + sum1
		if total == 0 {
			return 0, nil
		}
		return sum1 / total, nil
	}
	p, err := e.Prob(x)
	if err != nil {
		return 0, err
	}
	for i, c := range e.Classes {
		if c == 1 {
			return p[i], nil
		}
	}
	best := 0.0
	for _, v := range p {
		if v > best {
			best = v
		}
	}
	return best, nil
}

// Predict returns the class with the highest probability.
func (e *Ensemble) Predict(x []float64) (int, error) {
	p, err := e.Prob(x)
	if err != nil {
		return 0, err
	}
	best := 0
	for i := 1; i < len(p); i++ {
		if p[i] > p[best] {
			best = i
		}
	}
	if len(e.Classes) == 0 {
		return 0, fmt.Errorf("model has no classes")
	}
	return e.Classes[best], nil
}
