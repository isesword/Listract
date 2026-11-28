package listextract

import (
	"os"
	"testing"
)

func TestLoadEmbedded(t *testing.T) {
	e, err := LoadEmbedded()
	if err != nil {
		t.Fatal(err)
	}
	if e.Threshold != 0.3 {
		t.Fatalf("threshold=%v", e.Threshold)
	}
	if len(e.Ranker.Trees) != 700 || len(e.PageModel.Trees) != 700 {
		t.Fatalf("trees=%d/%d", len(e.Ranker.Trees), len(e.PageModel.Trees))
	}

	raw, err := os.ReadFile("testdata/page_0017.html")
	if err != nil {
		t.Fatal(err)
	}
	r, err := e.ExtractHTML(string(raw), "https://www.sxptc.com/Home/list/17/3308", nil)
	if err != nil {
		t.Fatal(err)
	}
	if r.Status != "list" || r.Main == nil || len(r.Entries) != 1 {
		t.Fatalf("status=%s main=%+v entries=%d", r.Status, r.Main, len(r.Entries))
	}
}

func TestEmptyModelDirUsesEmbedded(t *testing.T) {
	e, err := LoadExtractor("")
	if err != nil {
		t.Fatal(err)
	}
	if len(e.Ranker.Trees) != 700 {
		t.Fatalf("trees=%d", len(e.Ranker.Trees))
	}
}
