package listextract

import (
	"os"
	"testing"
)

func loadFixture(t *testing.T, name string) (*Extractor, string) {
	t.Helper()
	ext, err := LoadExtractor("../model")
	if err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile("testdata/" + name)
	if err != nil {
		t.Fatal(err)
	}
	return ext, string(raw)
}

func TestExtractPage17(t *testing.T) {
	ext, raw := loadFixture(t, "page_0017.html")
	r, err := ext.ExtractHTML(raw, "https://www.sxptc.com/Home/list/17/3308", nil)
	if err != nil {
		t.Fatal(err)
	}
	if r.Status != "list" || r.PageStatus != "list" {
		t.Fatalf("status=%s page=%s", r.Status, r.PageStatus)
	}
	if len(r.Page.Candidates) != 8 || r.Page.PageTextLen != 430 {
		t.Fatalf("candidates=%d textlen=%d", len(r.Page.Candidates), r.Page.PageTextLen)
	}
	if r.ListProb != 0.9872 || r.TopProb != 0.6981 {
		t.Fatalf("list_prob=%v top_prob=%v", r.ListProb, r.TopProb)
	}
	if r.Main == nil || r.Main.Selector != "div > div.container > div.list_xinx > ul.ul.clearfix" || r.Main.N != 1 {
		t.Fatalf("main=%+v", r.Main)
	}
	if len(r.Entries) != 1 || r.Entries[0].URL != "https://www.sxptc.com/Home/Detail/52112" {
		t.Fatalf("entries=%+v", r.Entries)
	}
	if r.Production.Action != "fast_list" {
		t.Fatalf("production=%+v", r.Production)
	}
}

func TestExtractPage456(t *testing.T) {
	ext, raw := loadFixture(t, "page_0456.html")
	r, err := ext.ExtractHTML(raw, "https://zsw.bjtu.edu.cn/f/newsCenter/articles/45c1b06cafba4a209c11fd441c77998b", nil)
	if err != nil {
		t.Fatal(err)
	}
	if r.Status != "list" || r.ListProb != 0.9544 {
		t.Fatalf("status=%s list_prob=%v", r.Status, r.ListProb)
	}
	if r.Main == nil || r.Main.Selector != "div.sec_2 > div.l_con > div.right > ul.news_list" || len(r.Entries) != 1 {
		t.Fatalf("main=%+v entries=%d", r.Main, len(r.Entries))
	}
}

func TestExtractPage1422(t *testing.T) {
	ext, raw := loadFixture(t, "page_1422.html")
	r, err := ext.ExtractHTML(raw, "https://www.ytvtc.com/jyw/info/1045/1218.htm", nil)
	if err != nil {
		t.Fatal(err)
	}
	if r.Status != "no_list" || r.ListProb != 0.2975 {
		t.Fatalf("status=%s list_prob=%v", r.Status, r.ListProb)
	}
	if len(r.Page.Candidates) != 22 || r.Main != nil || len(r.Entries) != 0 {
		t.Fatalf("candidates=%d main=%+v entries=%d", len(r.Page.Candidates), r.Main, len(r.Entries))
	}
	if r.Production.Action != "review" {
		t.Fatalf("production=%+v", r.Production)
	}
}

func TestCalibrationBoundaries(t *testing.T) {
	ext, err := LoadExtractor("../model")
	if err != nil {
		t.Fatal(err)
	}
	if got := ext.Calibrate(0); got != ext.Calibration[0][1] {
		t.Fatalf("low=%v", got)
	}
	if got := ext.Calibrate(1); got != ext.Calibration[len(ext.Calibration)-1][1] {
		t.Fatalf("high=%v", got)
	}
}
