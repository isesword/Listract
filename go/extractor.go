package listextract

import (
	"encoding/json"
	"fmt"
	"io/fs"
	"math"
	"os"
	"path"
	"sort"
	"strings"
)

type policy struct {
	Threshold        float64     `json:"threshold"`
	Source           string      `json:"source"`
	ScoreCalibration [][]float64 `json:"score_calibration"`
}

// Extractor holds the two JSON models and the policy. It is safe for concurrent
// reads after construction; no model is mutated during extraction.
type Extractor struct {
	Ranker      *Ensemble
	PageModel   *Ensemble
	Threshold   float64
	Calibration [][2]float64
}

func LoadExtractor(modelDir string) (*Extractor, error) {
	if strings.TrimSpace(modelDir) == "" {
		return LoadEmbedded()
	}
	return loadExtractorFS(os.DirFS(modelDir), ".")
}

func loadExtractorFS(fsys fs.FS, dir string) (*Extractor, error) {
	r, err := LoadJSONFS(fsys, path.Join(dir, "ranker_v4.json"))
	if err != nil {
		return nil, err
	}
	p, err := LoadJSONFS(fsys, path.Join(dir, "page_status_v4.json"))
	if err != nil {
		return nil, err
	}
	var pol policy
	b, err := fs.ReadFile(fsys, path.Join(dir, "policy_v4.json"))
	if err != nil {
		return nil, err
	}
	if err := json.Unmarshal(b, &pol); err != nil {
		return nil, err
	}
	threshold := pol.Threshold
	if threshold == 0 {
		threshold = 0.35
	}
	cal := make([][2]float64, 0, len(pol.ScoreCalibration))
	for _, pair := range pol.ScoreCalibration {
		if len(pair) >= 2 {
			cal = append(cal, [2]float64{pair[0], pair[1]})
		}
	}
	return &Extractor{Ranker: r, PageModel: p, Threshold: threshold, Calibration: cal}, nil
}

func (e *Extractor) Calibrate(raw float64) float64 {
	if len(e.Calibration) == 0 {
		return raw
	}
	if raw <= e.Calibration[0][0] {
		return e.Calibration[0][1]
	}
	last := e.Calibration[len(e.Calibration)-1]
	if raw >= last[0] {
		return last[1]
	}
	for i := 1; i < len(e.Calibration); i++ {
		x0, y0 := e.Calibration[i-1][0], e.Calibration[i-1][1]
		x1, y1 := e.Calibration[i][0], e.Calibration[i][1]
		if raw <= x1 {
			den := math.Max(1e-12, x1-x0)
			t := (raw - x0) / den
			return y0 + t*(y1-y0)
		}
	}
	return raw
}

// Rank scores every candidate and returns them sorted by calibrated score.
func (e *Extractor) Rank(a *Analysis) ([]*Candidate, error) {
	for _, c := range a.Candidates {
		raw, err := e.Ranker.Score(candidateVector(c, a, e.Ranker.FeatureNames))
		if err != nil {
			return nil, err
		}
		c.ModelScore = round6(e.Calibrate(raw))
	}
	ranked := append([]*Candidate(nil), a.Candidates...)
	sort.SliceStable(ranked, func(i, j int) bool { return ranked[i].ModelScore > ranked[j].ModelScore })
	return ranked, nil
}

type pageDecision struct {
	Status    string             `json:"status"`
	PageProbs map[string]float64 `json:"page_probs"`
	ListProb  float64            `json:"list_prob"`
	TopProb   float64            `json:"top_prob"`
}

func (e *Extractor) Status(a *Analysis, ranked []*Candidate) (pageDecision, error) {
	if len(ranked) == 0 {
		return pageDecision{Status: "no_list", PageProbs: map[string]float64{}, ListProb: 0, TopProb: 0}, nil
	}
	raw, err := e.PageModel.Score(pageVector(a, ranked, e.PageModel.FeatureNames))
	if err != nil {
		return pageDecision{}, err
	}
	p := round4(raw)
	status := "no_list"
	if p >= e.Threshold {
		status = "list"
	}
	return pageDecision{
		Status: status, PageProbs: map[string]float64{"0": round4(1 - raw), "1": p},
		ListProb: p, TopProb: round4(ranked[0].ModelScore),
	}, nil
}

func round4(x float64) float64 { return math.RoundToEven(x*10000) / 10000 }
func round6(x float64) float64 { return math.RoundToEven(x*1000000) / 1000000 }

func joinErrors(errs []error) error {
	var parts []string
	for _, e := range errs {
		if e != nil {
			parts = append(parts, e.Error())
		}
	}
	if len(parts) == 0 {
		return nil
	}
	return fmt.Errorf("%s", strings.Join(parts, "; "))
}
