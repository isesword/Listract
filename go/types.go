package listextract

// Entry is one row of a list candidate.
type Entry struct {
	Title      string `json:"title"`
	TitleKey   string `json:"title_key,omitempty"`
	URL        string `json:"url"`
	Text       string `json:"text,omitempty"`
	Date       string `json:"date,omitempty"`
	Year       string `json:"year,omitempty"`
	KW         bool   `json:"kw,omitempty"`
	Detail     bool   `json:"detail,omitempty"`
	External   bool   `json:"external,omitempty"`
	LinkMode   string `json:"link_mode,omitempty"`
	LinkStatus string `json:"link_status,omitempty"`
}

// Candidate carries both structural fields and extracted entries.
type Candidate struct {
	Tag              string  `json:"tag"`
	Cls              string  `json:"cls"`
	ID               string  `json:"id"`
	Family           string  `json:"family"`
	TemplateSig      string  `json:"template_sig"`
	Sig              string  `json:"sig"`
	Loose            bool    `json:"loose"`
	ElIdx            int     `json:"el_idx"`
	Selector         string  `json:"selector"`
	N                int     `json:"n"`
	LinkMode         string  `json:"link_mode"`
	LinkStatus       string  `json:"link_status"`
	ClickEntries     int     `json:"click_entries"`
	Score            float64 `json:"score"`
	Heuristic        float64 `json:"heuristic_score"`
	DateRatio        float64 `json:"date_ratio"`
	KWRatio          float64 `json:"kw_ratio"`
	YearRatio        float64 `json:"year_ratio"`
	DetailRatio      float64 `json:"detail_ratio"`
	ExtRatio         float64 `json:"ext_ratio"`
	UniqRatio        float64 `json:"uniq_ratio"`
	UniqTitle        float64 `json:"uniq_title_ratio"`
	TitleLenStd      float64 `json:"title_len_std"`
	NavRatio         float64 `json:"nav_ratio"`
	AvgLen           float64 `json:"avg_len"`
	BLScore          int     `json:"bl_score"`
	NumericRatio     float64 `json:"numeric_ratio"`
	NumericCells     int     `json:"numeric_cells"`
	Share            float64 `json:"share"`
	Prior            int     `json:"prior"`
	LinkDensity      float64 `json:"link_density"`
	TextDensity      float64 `json:"text_density"`
	Depth            int     `json:"depth"`
	ChildCount       int     `json:"child_count"`
	ChildRatio       float64 `json:"child_ratio"`
	IsTable          bool    `json:"is_table"`
	HasPagination    bool    `json:"has_pagination"`
	CtxLandmark      int     `json:"ctx_landmark"`
	CtxNavTok        int     `json:"ctx_nav_tok"`
	CtxFooterTok     int     `json:"ctx_footer_tok"`
	CtxWidgetTok     int     `json:"ctx_widget_tok"`
	HeadingLen       int     `json:"ctx_heading_len"`
	HeadingBoiler    int     `json:"ctx_heading_boiler"`
	HiddenAnc        int     `json:"hidden_ancestor"`
	InArticleBody    int     `json:"in_article_body"`
	ContainsBody     int     `json:"contains_article_body"`
	InArticlePr      int     `json:"in_article_prose"`
	ContainsPr       int     `json:"contains_article_prose"`
	SingleRow        int     `json:"single_row"`
	EntryTextMean    float64 `json:"entry_text_len_mean"`
	EntryTitleMean   float64 `json:"entry_title_len_mean"`
	EntrySummary     float64 `json:"entry_summary_ratio"`
	EntryMaxShare    float64 `json:"entry_text_max_share"`
	EntryTitleCV     float64 `json:"entry_title_cv"`
	RootCand         float64 `json:"root_cand"`
	ParentResidChars int     `json:"parent_resid_chars"`
	ParentResidShare float64 `json:"parent_resid_share"`
	ParentResidDens  float64 `json:"parent_resid_density"`
	AncNav           int     `json:"anc_nav"`
	AncHeader        int     `json:"anc_header"`
	AncFooter        int     `json:"anc_footer"`
	AncAside         int     `json:"anc_aside"`
	AncArticle       int     `json:"anc_article"`
	AncMain          int     `json:"anc_main"`
	InContent        int     `json:"in_content_region"`
	RoleNav          int     `json:"role_nav"`
	RoleHeader       int     `json:"role_header"`
	RoleFooter       int     `json:"role_footer"`
	RoleAside        int     `json:"role_aside"`
	RoleContent      int     `json:"role_content"`
	RoleGeneric      int     `json:"role_generic"`
	LegalRatio       float64 `json:"entry_legal_ratio"`
	Placeholder      float64 `json:"entry_placeholder_ratio"`
	Attachment       float64 `json:"entry_attachment_ratio"`
	ArticleRelated   int     `json:"article_related"`
	DupRatio         float64 `json:"dup_ratio"`
	SectionRatio     float64 `json:"section_ratio"`
	NearPagi         int     `json:"near_pagi"`
	MoreLink         int     `json:"more_link"`
	ImgItemRatio     float64 `json:"img_item_ratio"`
	ShortItemRatio   float64 `json:"short_item_ratio"`
	Pos              float64 `json:"pos"`
	RawRank          int     `json:"raw_rank"`
	ParentCand       int     `json:"parent_cand"`
	ModelScore       float64 `json:"model_score"`
	Entries          []Entry `json:"entries,omitempty"`
	Samples          []Entry `json:"samples,omitempty"`
}

// Analysis is page state shared by candidate and page vectors.
type Analysis struct {
	Candidates          []*Candidate
	PageTextLen         int
	PageLinks           int
	PageTables          int
	PageInputs          int
	PageForms           int
	PageImgs            int
	PageCarousels       int
	PageHasMain         int
	PageMainTextLen     int
	PageMainShare       float64
	ProseRatio          float64
	ProseChars          int
	PageAnchors         int
	ArticleNav          bool
	ArticleTextChars    int
	ArticleTextShare    float64
	ArticleLinkDensity  float64
	ArticleBlockHint    int
	ArticleBlockTag     string
	ArticleProseChars   int
	ArticleProseShare   float64
	ArticleProseDensity float64
	H1Count             int
	H1Len               int
	TitleLen            int
	TitleText           string
	H1Text              string
	PDFLinks            int
	AttachmentLinks     int
	ArticleMeta         int
	ArticleMetaCount    int
	PageURL             string
	PageText            string
	Selects             int
	ProvLabels          int
	NumericRows         int
	ProvClick           int
	YearClick           int
	Labels              int
	FilterSignal        bool
}
