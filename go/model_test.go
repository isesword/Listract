package listextract

import (
	"os"
	"path/filepath"
	"testing"
)

func writeTemp(t *testing.T, body string) string {
	t.Helper()
	dir := t.TempDir()
	path := filepath.Join(dir, "model.json")
	if err := os.WriteFile(path, []byte(body), 0o644); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestLoadAndScoreSynthetic(t *testing.T) {
	body := `{
      "version": "test",
      "feature_names": ["a", "b"],
      "classes": [0, 1],
      "trees": [[
        {"f": 0, "t": 0.5, "l": 1, "r": 2},
        {"p": [0.9, 0.1]},
        {"f": 1, "t": 0.7, "l": 3, "r": 4},
        {"p": [0.2, 0.8]},
        {"p": [0.6, 0.4]}
      ]]
    }`
	e, err := LoadJSON(writeTemp(t, body))
	if err != nil {
		t.Fatal(err)
	}
	if len(e.FeatureNames) != 2 || len(e.Trees) != 1 {
		t.Fatalf("bad shape: %+v", e)
	}
	// a=0.1 -> leaf 1; probability class 1 = 0.1
	p, err := e.Score([]float64{0.1, 0})
	if err != nil {
		t.Fatal(err)
	}
	if p != 0.1 {
		t.Fatalf("score=%v want 0.1", p)
	}
	// a=0.9,b=0.9 -> leaf 4; probability class 1 = 0.4
	p, err = e.Score([]float64{0.9, 0.9})
	if err != nil {
		t.Fatal(err)
	}
	if p != 0.4 {
		t.Fatalf("score=%v want 0.4", p)
	}
}

func TestFeatureLengthMismatch(t *testing.T) {
	body := `{"version":"t","feature_names":["a","b"],"classes":[0,1],"trees":[[{"p":[1]}]]}`
	e, err := LoadJSON(writeTemp(t, body))
	if err != nil {
		t.Fatal(err)
	}
	if _, err := e.Score([]float64{1}); err == nil {
		t.Fatal("expected feature length error")
	}
}
