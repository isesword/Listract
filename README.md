<p align="right"><b>English</b> · <a href="README.zh-CN.md">简体中文</a></p>

# Listract

<p align="center">
  <a href="https://isesword.github.io/Listract/">
    <img src="docs/assets/social-preview.png" alt="Listract — structural list extraction for Python and Go" width="100%">
  </a>
</p>

<p align="center">
  <a href="https://github.com/isesword/Listract/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/isesword/Listract/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://pypi.org/project/listract/"><img alt="PyPI" src="https://img.shields.io/pypi/v/listract?color=8B5CF6"></a>
  <a href="https://github.com/isesword/Listract/releases/tag/v0.1.1"><img alt="Release 0.1.1" src="https://img.shields.io/badge/release-0.1.1-8B5CF6"></a>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="Go 1.23+" src="https://img.shields.io/badge/Go-1.23%2B-00ADD8?logo=go&logoColor=white">
  <img alt="Model bundled" src="https://img.shields.io/badge/model-bundled-8B5CF6">
  <img alt="Parity 1,820 pages" src="https://img.shields.io/badge/parity-1%2C820%20pages-3FB950">
  <img alt="MIT License" src="https://img.shields.io/badge/license-MIT-0EA5E9">
</p>

<p align="center">
  <a href="https://isesword.github.io/Listract/">Live site</a> ·
  <a href="https://isesword.github.io/Listract/zh/">中文主页</a> ·
  <a href="https://pypi.org/project/listract/">PyPI</a> ·
  <a href="docs/PARITY.md">Parity report</a> ·
  <a href="docs/DISTRIBUTION.md">Distribution</a> ·
  <a href="docs/MODEL_CONTRACT.md">Model contract</a>
</p>

> **Listract = List + Extract.** Structural list extraction for raw HTML — one JSON model, two native runtimes, and no model download for users.

Listract is not another site-specific scraper. It answers a structural question: **given an HTML document, is the main content a list, which container is the list, what are the cleaned entries, and how should production route the result?**

The public release is **0.1.1**. The extraction model keeps its internal version **v4.3**.

## See it parse

One real page: `curl` downloads **1 HTML document**, Listract finds **1 main `<ol>`**, and returns **19 `<li>` entries**.

<p align="center">
  <img src="docs/assets/listract-demo.gif" alt="Terminal demo: curl downloads one HTML page, ListExtractor prints status, selector, and entries" width="900">
</p>

## Why Listract

Template-based extraction breaks when a site redesigns. Selector libraries grow into maintenance debt. Listract treats "is this a list?" as a structural model problem:

- **Candidate ranking**: generate structural candidates from the DOM and rank them with 134 features to find the most likely main list.
- **Page-level decision**: use 162 page features to classify the document as `list` or `no_list`, avoiding article, navigation, and filter pages.
- **Container fusion**: combine model score and structural score at 0.75 / 0.25.
- **Entry cleaning**: normalize title, URL, date, year, keywords, detail links, and external links.
- **Production routing**: return `fast_list`, `review`, or `slow_no` so high-confidence results can move quickly while ambiguous pages go to review.

The goal is not one selector to rule every site. It is a testable, auditable, cross-language decision pipeline.

## Design principles

**1. Model as data**

The model is not hidden in code. Feature names, tree structure, leaf probabilities, and calibration points live in auditable JSON. Runtime code interprets the model; it does not quietly replace it with hand-tuned thresholds.

**2. Two runtimes, one contract**

Python and Go parse their own DOM, compute their own features, and traverse their own trees. They never call each other. They share one JSON model and one semantic output contract.

The cost is maintaining two implementations. The benefit is a Python path for experimentation and batch work, a Go path for high-throughput embedding, and a parity suite that can compare both page by page.

**3. Structure first, templates last**

No host allowlists. No site-specific selector patches. When the model is wrong, inspect the features and the parse tree instead of adding a rule that hides the error.

**4. Production-readable output**

A result carries more than `list / no_list`: probability, main container, entries, production action, and input health. Upstream systems can decide whether to ingest directly or send the page to review.

## Architecture

<p align="center">
  <img src="docs/assets/architecture.svg" alt="Listract architecture, rendered from Mermaid" width="600">
</p>

The diagram above is rendered from the Mermaid source below. The GitHub Pages site renders the same Mermaid live.

<details>
<summary>Mermaid source</summary>

```mermaid
flowchart TB
  A["Raw HTML + URL"] --> B["DOM parse"]
  B --> C["Candidate generation"]
  C --> D["134D candidate features"]
  C --> E["162D page features"]
  D --> F["Candidate ranker · 700 trees"]
  E --> G["Page model · 700 trees"]
  F --> H["Top-K candidates"]
  G --> I["list / no_list"]
  H --> J["Container fusion<br/>0.75 model + 0.25 structure"]
  I --> J
  J --> K["Entry cleaning + URL normalization"]
  K --> L["production.action + input_health"]

  classDef input fill:#10131c,stroke:#394154,color:#e9edf5;
  classDef python fill:#151326,stroke:#8b5cf6,color:#e9edf5;
  classDef page fill:#0b1720,stroke:#22d3ee,color:#e9edf5;
  classDef output fill:#0e1a14,stroke:#3fb950,color:#e9edf5;
  class A,B input;
  class C,D,F,H,J,K python;
  class E,G,I page;
  class L output;
```

</details>

## Runtimes

| Runtime | Best for | DOM parser | Model |
|---|---|---|---|
| Python | offline batch work, experiments, click expansion | lxml | same JSON |
| Go | online / high-throughput / embedded use | `x/net/html` | same JSON |

Python also contains fetch, click expansion, pagination/manifest, and update-diff utilities. The Go library focuses on the core extraction path. The caller supplies HTML; Go does not make HTTP requests.

## Quickstart

### Python

```bash
pip install listract
```

```python
from listract import ListExtractor

extractor = ListExtractor()
result = extractor.extract_html(raw_html, page_url)

print(result["status"])                 # list / no_list
print(result["main"]["selector"])       # main list container
print(len(result["entries"]))           # cleaned entries
print(result["production"]["action"])   # fast_list / review / slow_no
```

`ListExtractor()` loads `listract/model/` from inside the wheel. No separate model download is required. Set `LIST_EXTRACT_MODEL_DIR` only when overriding with a custom model.

`list_extract_v4` remains available as the v4 runtime package name; `listract` is the public facade.

### Go

Use the module from your own Go project:

```bash
go get github.com/isesword/Listract/go
```

Run the repository example:

```bash
git clone https://github.com/isesword/Listract.git
cd Listract/go
go test ./...
go run ./cmd/extract testdata/page_0017.html \
  "https://www.sxptc.com/Home/list/17/3308"
```

```go
import listract "github.com/isesword/Listract/go"

ext, err := listract.LoadEmbedded()
if err != nil {
    panic(err)
}

result, err := ext.ExtractHTML(rawHTML, pageURL, nil)
if err != nil {
    panic(err)
}

fmt.Println(result.Status)
fmt.Println(result.Production.Action)
fmt.Println(result.Main.Selector)
fmt.Println(len(result.Entries))
```

`LoadEmbedded()` loads the JSON model compiled into the binary. For an external model directory, use `LoadExtractor("model")`; `LoadExtractor("")` also uses the embedded model.

## Output contract

| Field | Meaning |
|---|---|
| `status` | Final business status: `list` / `no_list` |
| `page_status` | Raw page-model status |
| `list_prob` | Probability that the page is a list |
| `top_prob` | Model probability of the top candidate |
| `main` | Main container: selector, entry count, model score, structural score |
| `entries` | Cleaned entry array |
| `production.action` | `fast_list` / `review` / `slow_no` |
| `input_health` | Input health flags: empty DOM, no candidates, too little text, and similar cases |

Entry fields include `title`, `url`, `date`, `year`, `kw`, `detail`, `external`, `link_mode`, and `link_status`.

## Model

`model/` is the single source of truth:

| File | Purpose | Features | Trees | Nodes |
|---|---|---:|---:|---:|
| `ranker_v4.json` | candidate ranking | 134 | 700 | 167,336 |
| `page_status_v4.json` | page decision | 162 | 700 | 50,130 |
| `policy_v4.json` | thresholds and calibration | - | - | - |

The model is about **8.4 MB**. Go cold load is about **85 ms**, parsed memory is about **23 MB**, candidate scoring is about **4.8 µs**, and page scoring is about **6.6 µs**.

File sizes, SHA-256 digests, dimensions, and tree counts are recorded in `model/MANIFEST.json`. Release checks must validate them.

To make distribution self-contained, the repository contains two generated mirrors:

- `python/listract/model/`: package data inside the Python wheel;
- `go/model/`: compiled into the Go binary with `go:embed`.

After changing the root model:

```bash
python tools/sync_model.py
python tools/sync_model.py --check
```

Do not treat the mirrors as a second hand-maintained model. Change the root model, then sync.

See [`docs/DISTRIBUTION.md`](docs/DISTRIBUTION.md) for wheel and Go binary packaging.

## Quality baseline

Full parity run: 1,820 pages, same DOM, same URL, same JSON model.

| Metric | Result |
|---|---:|
| `status` / `page_status` | 1820 / 1820 identical |
| `production.action` | 1820 / 1820 identical |
| `main_n` | 1820 / 1820 identical |
| Entry count | 1820 / 1820 identical |
| Non-URL entry fields | 14227 / 14227 identical |
| `list_prob` | 1811 / 1820, max delta 0.0129 |
| `top_prob` | 1801 / 1820, max delta 0.0923 |
| `main_selector` | 1819 / 1820; 1627 differ only by ancestor path |

All production decision fields have zero differences. Remaining differences come from libxml2 vs `x/net/html` recovery on malformed HTML and a small amount of URL normalization. No rule patches hide them. See [`docs/PARITY.md`](docs/PARITY.md) for the method and the differing pages.

## Repository layout

```text
Listract/
├── model/                     canonical JSON model and manifest
├── python/
│   ├── listract/              public facade + bundled model
│   ├── list_extract_v4/       v4 Python runtime
│   └── tests/                 model, production, facade tests
├── go/                        Go runtime and command entry points
│   ├── embed.go               go:embed bundled model
│   ├── model/                 embedded model mirror
│   ├── model.go               JSON tree inference
│   ├── candidate.go            candidate generation
│   ├── features.go             134 / 162 feature implementation
│   ├── extractor.go            ranking and page status
│   ├── extract.go              container, entries, production routing
│   └── cmd/                   extract / batch / features / bench / verify
├── .github/
│   ├── workflows/             CI + GitHub Pages
│   └── ISSUE_TEMPLATE/        structured issue forms
├── docs/
│   ├── assets/                site styles, logo, social preview
│   ├── index.html             English GitHub Pages site
│   ├── zh/index.html          Chinese GitHub Pages site
│   ├── DISTRIBUTION.md        bundled model and distribution
│   ├── MODEL_CONTRACT.md      JSON model contract
│   └── PARITY.md              full parity method and results
├── tools/
│   ├── export_page_vectors.py Python feature vector export
│   └── sync_model.py          sync root model to Python / Go mirrors
├── AGENT.md                   engineering rules for future contributors
├── CITATION.cff               citation metadata
├── CODE_OF_CONDUCT.md          community conduct
├── CONTRIBUTING.md            contribution guide
├── SECURITY.md                security policy
├── README.zh-CN.md            Chinese README
└── LICENSE                    MIT
```

## Boundaries

- No HTTP service; no Go-to-Python call; no CGO embedding of CPython.
- The Go core library does not fetch pages. HTML is supplied by the caller. For click expansion, the caller passes `clickLinks`.
- No host allowlists or selector patches.
- Python `click_resolver`, `fetch`, `manifest`, and `update` are not ported to Go. This is an explicit boundary, not an omission.

## Development

```bash
# Python
PYTHONPATH=python python -m unittest discover -s python/tests -v

# Go
cd go
go test ./...
go vet ./...
```

For full batch processing and parity, see [`docs/PARITY.md`](docs/PARITY.md). Before changing the model, features, or API, read [`AGENT.md`](AGENT.md) and [`docs/MODEL_CONTRACT.md`](docs/MODEL_CONTRACT.md).

## GitHub-native

- **Live site**: English and Chinese pages, deployed by GitHub Pages.
- **Mermaid architecture**: the README embeds a Mermaid-rendered SVG and keeps the source in a details block; the live site renders the same Mermaid.
- **Release**: tagged assets, wheel, and source bundle under Releases.
- **CI**: Python 3.9 / 3.12, Go test/vet/build, and an assertion that the wheel contains the model.
- **Community**: issue forms, pull request template, security policy, and contribution guide.
- **Citation**: `CITATION.cff` enables GitHub's “Cite this repository” action.

## License

MIT. Commercial use, modification, and redistribution are allowed; keep the copyright and license notice. The JSON model ships with the code under the same license.
