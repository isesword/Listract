# AGENT.md

本文件是 Listract 仓库的工程约定，面向后续接手这个项目的 AI Agent 和工程师。开始修改代码前先读这里，再读 `docs/MODEL_CONTRACT.md`。

## 1. 项目身份

- 对外名称：**Listract（列析）**
- 定位：跨语言、可复现的网页列表结构抽取引擎
- 公开发行版本：v0.1.0（底层抽取模型仍为 v4.3）
- 核心承诺：Python 与 Go 两套独立实现，共用同一份 JSON 模型，结果可逐页对拍

## 2. 不可违反的约束

1. **模型只用 JSON**。不引入 `.lxt`、ONNX、pickle、二进制权重或任何需要原生扩展的模型格式。
2. **不做 HTTP 服务化**。不要为了“方便调用”加 FastAPI、gRPC 或常驻推理服务。
3. **不做跨语言运行时调用**。Go 不调用 Python，Python 不调用 Go，不使用 CGO 嵌 CPython。
4. **不维护站点规则**。不添加 host 白名单、站点 selector 补丁、人工阈值规则来掩盖模型错误。
5. **不改模型 JSON 的手工结构**。模型是训练侧导出的产物；需要改模型时走训练/导出流程，并更新 `model/MANIFEST.json`。Python/Go 包内的模型是生成镜像，不能直接改；改完根模型后跑 `python tools/sync_model.py`。
6. **两边语义必须一致**。改特征、改容器逻辑或改生产分流时，必须同步检查 Python 和 Go，不能只改一边。

## 3. 架构地图

```text
HTML + URL
   │
   ▼
DOM 解析
   │
   ▼
候选生成
   │
   ├── 134 维候选特征 → ranker_v4.json → Top-K
   │
   └── 162 维页面特征 → page_status_v4.json → list/no_list
   │
   ▼
主容器融合（0.75 model + 0.25 结构分）
   │
   ▼
条目清洗
   │
   ▼
production.action + input_health
```

职责边界：

| 层 | Python | Go |
|---|---|---|
| DOM | lxml | `x/net/html` + `htmlquery` |
| 候选/特征 | `features.py` | `candidate.go`、`pageinfo.go`、`features.go` |
| 模型推理 | `model.py` | `model.go` |
| 编排 | `extractor.py` | `extractor.go`、`extract.go` |
| 抓取/点击/分页/更新 | `fetch.py`、`click_resolver.py`、`manifest.py`、`update.py` | 不在 Go 核心库范围内 |

## 4. 对外接口

Python：

```python
from listract import ListExtractor

extractor = ListExtractor()
result = extractor.extract_html(raw_html, page_url)
```

`listract` 是对外门面，`list_extract_v4` 是 v4 运行时包；不要删除后者，已有接入仍可能使用它。

Go：

```go
ext, err := listextract.LoadEmbedded()
result, err := ext.ExtractHTML(rawHTML, pageURL, nil)
```

`LoadEmbedded()` 使用 `go:embed` 编译进二进制的模型；`LoadExtractor("model")` 保留给外置模型，`LoadExtractor("")` 同样走内嵌模型。Go 的 HTML 由调用方传入，核心库不抓网页。需要点击展开时，由上游传入 `clickLinks`。

输出字段的语义契约见 README 的“输出契约”。Go 的 `Extraction` 结构不要求与 Python dict 的序列化形状逐字节相同，但字段语义必须一致。

## 5. 模型契约

模型文件：

- `model/ranker_v4.json`：134 维，700 树
- `model/page_status_v4.json`：162 维，700 树
- `model/policy_v4.json`：阈值 0.30 与校准点
- `model/MANIFEST.json`：大小、sha256、维度、树数

推理规则：

- 特征顺序只认 `feature_names`，不认代码里的常量下标。
- 树节点 `x[f] <= t` 走左，否则走右。
- 叶子概率长度必须等于 `classes` 长度。
- float64，不用 float32 压缩阈值。
- Python 的 `round()` 是银行家舍入；Go 侧对应使用 `math.RoundToEven`，不要改回 `math.Round`。

模型 hash 校验以 `model/MANIFEST.json` 为准。替换模型必须同步更新清单和文档。

分发包内的模型镜像：

- `python/listract/model/`：wheel 的 package data，`ListExtractor()` 默认读取；
- `go/model/`：`go:embed` 的编译输入，`LoadEmbedded()` 默认读取。

根 `model/` 是唯一源。改模型后必须执行：

```bash
python tools/sync_model.py
python tools/sync_model.py --check
```

`--check` 用于发布前确认镜像与根模型 sha256 一致。

## 6. 对拍协议

### 6.1 模型层

```bash
cd go
go run ./cmd/verify ../model/page_status_v4.json /tmp/page_vectors.jsonl
```

判定：`max|go-python| <= 1e-12`。

### 6.2 全量特征与业务层

使用同一份 `candidates_all.jsonl` 和本地 DOM：

```bash
cd go
go build -o /tmp/le_batch ./cmd/batch
/tmp/le_batch ../model /path/to/candidates_all.jsonl > /tmp/go_batch_all.jsonl
```

Python 逐页调用 `ListExtractor.extract_html()`，对比：

- `status`
- `page_status`
- `production.action`
- `main_n`
- entries 条数
- entries 非 URL 字段
- `list_prob`
- `top_prob`
- `main_selector`
- 候选总数

当前基线（1820 页）：

- `status`、`page_status`、`production.action`、`main_n`、entries 条数：**全部 0 差异**
- entries 非 URL 字段：**14227 / 14227 一致**
- `list_prob`：9 页小数差，最大 0.0129
- `top_prob`：19 页小数差，最大 0.0923
- `main_selector`：仅 1627 祖先路径不同
- 候选总数：4 页不同

这些残差来自 libxml2 与 `x/net/html` 的畸形 HTML 解析树差异，以及 URL 字符串规范化。**不要为了让概率看起来完全一致而添加规则补丁。** 如果验收标准变成“概率逐位为 0”，正确方向是统一解析器行为，不是改特征。

### 6.3 单页定位

```bash
cd go
go run ./cmd/features ../model testdata/page_0017.html \
  "https://www.sxptc.com/Home/list/17/3308" \
  "div > div.container > div.list_xinx > ul.ul.clearfix"
```

再用 Python 的 `analyze_html()`、`candidate_features`、`page_features` 输出命名特征，逐项对比。

## 7. 修改流程

### 改特征

1. 先确认 Python 侧特征定义和模型 `feature_names` 是否已包含该维度。
2. 若只是运行时实现修正，同步改 Go 的 `features.go` 和 `candidateField` 映射。
3. 加一个真实页夹具或已有页断言。
4. 跑 `go test ./...`、Python 15 项测试、全量对拍。

### 改模型

1. 走训练/导出流程，生成新的 JSON 目录，不原地覆盖旧模型。
2. 更新 `MANIFEST.json` 和 `docs/MODEL_CONTRACT.md`。
3. 两边同时加载新模型，跑模型层对拍和全量业务层对拍。
4. 更新 `docs/PARITY.md` 的基线数字。

### 改 API

1. 先判断是否破坏已有 Python `list_extract_v4` / Go `listextract` 接入。
2. 优先新增字段，不重命名已有字段。
3. 同步 README、AGENT.md、MODEL_CONTRACT.md。
4. Go 输出结构变化要重新跑 `cmd/extract` 和 `cmd/batch`。

## 8. 代码风格

Go：

- `gofmt` 必须通过；提交前跑 `go vet ./...`。
- 不引入新依赖，除非有明确必要，并说明对发布包大小和跨平台的影响。
- 保持 `Extraction` 的零值可读；错误通过 `error` 返回，不要 panic 作为正常控制流。

Python：

- 保持 Python 3.9+ 兼容。
- 默认使用包内 `listract/model/`；`LIST_EXTRACT_MODEL_DIR` 只用于覆盖自定义模型，不是启动前提。
- 新增公开 API 时同步更新 `python/listract/__init__.py` 的 `__all__`。

通用：

- 注释解释“为什么”，不重复“做了什么”。
- 不在仓库里提交临时对拍产物、`.venv`、缓存或大体量 DOM 数据集。
- 文档中的数字必须来自可复跑的命令，不凭记忆写。

## 9. 常用命令

```bash
# Python 测试
PYTHONPATH=python python -m unittest discover -s python/tests -v

# Go 测试与静态检查
cd go
go test ./...
go vet ./...

# 单页抽取（默认使用内嵌模型）
go run ./cmd/extract testdata/page_0017.html \
  "https://www.sxptc.com/Home/list/17/3308"

# 全量批处理（默认使用内嵌模型）
go run ./cmd/batch /path/to/candidates_all.jsonl
```

## 10. 发布检查

- [ ] `model/MANIFEST.json` 的 sha256 与文件一致
- [ ] Python 测试通过（当前 15 项）
- [ ] `python tools/sync_model.py --check` 通过
- [ ] Python wheel 内含 `listract/model/*.json`
- [ ] Go `TestLoadEmbedded` 通过（无需外置模型）
- [ ] Go 测试通过
- [ ] `go vet ./...` 通过
- [ ] README、AGENT.md、PARITY.md、DISTRIBUTION.md 与当前行为一致
- [ ] 发布包包含根 `model/`、`python/`（含内置模型）、`go/`（含内置模型）、`docs/`、`tools/`、`LICENSE`
- [ ] 发布包解压后能独立跑 Python 测试和 Go 测试
- [ ] 不把旧版临时文件、缓存、虚拟环境打进包
- [ ] `docs/index.html`、`docs/zh/index.html`、`docs/assets/*` 与 README 中的双语主页链接可用
- [ ] GitHub Pages 从 `main` / `docs` 或 Actions 正常发布
- [ ] 仓库描述、topics、homepage、social preview 已设置

## 11. 当前边界与已知差异

- Go 不实现 `fetch`、`click_resolver`、`manifest`、`update`；需要这些能力时由 Python 侧或上游系统完成。
- Go module 是 `github.com/isesword/Listract/go`，包名保持 `listextract`。二进制内嵌模型，Go 用户不需要额外下载模型。
- `main_selector` 允许字符串不完全相同，但必须指向同一个主容器，且 `main_n` / entries 一致。
- entries URL 允许百分号编码与中文字符的规范化差异，但必须指向同一资源；非 URL 字段必须一致。
- 概率残差未经用户明确同意，不要自行宣布“已完全 parity”。

## 12. 遇到不确定时

以下情况先停下来问，不要自行扩大范围：

- 要改模型语义、特征集合或验收标准；
- 要把 Go 补成抓取/点击/分页全功能；
- 要把项目改成 HTTP 服务或跨语言调用；
- 要重命名 Python 包或 Go module；
- 要删除或覆盖用户已有的发布包、数据或模型文件。

## 13. GitHub 发布与主页

- 公开仓库：`https://github.com/isesword/Listract`
- 项目主页：`https://isesword.github.io/Listract/`（英文）
- 中文主页：`https://isesword.github.io/Listract/zh/`
- 仓库描述：`Cross-language structural list extraction for Python and Go. One JSON model, two native runtimes, model bundled, parity auditable.`
- Topics：`list-extraction`、`web-scraping`、`html`、`structured-data`、`python`、`golang`、`machine-learning`、`json-model`、`dom`、`github-pages`
- 主页源文件是 `docs/index.html`（英文）和 `docs/zh/index.html`（中文），样式在 `docs/assets/site.css`；静态资源全部走相对路径，不要改成 `/assets/...` 这类根路径。中文页的 `../assets/...` 是相对 `docs/zh/` 的正确路径。
- `docs/assets/social-preview.png` 是 1280×640 的 GitHub 社交预览图；`docs/assets/landing.png` 是主页首屏截图。两张图都由 `docs/assets/social.html` 或 `docs/index.html` 用 Chrome headless 渲染，截图源文件不要当生产页面发布。
- Pages 部署走 `.github/workflows/pages.yml`，仓库的 Pages Source 必须设为 **GitHub Actions**；如果改成 `main /docs` 分支部署，就删掉或停用该 workflow，避免两套发布路径。
- CI 走 `.github/workflows/ci.yml`：Python 3.9 / 3.12、Go test/vet/build、wheel 内模型断言。CI 不通过不要发版。
- 主页中的 GitHub 链接由 `*.github.io` 推断 owner，本地预览回退 `isesword`；仓库名固定 `Listract`。改仓库名时同步改 `data-repo-link`、`data-repo-file` 和 README 链接。
- 不在 README 或主页写虚假的 star / fork / 用户数；所有指标必须来自可复跑的对拍或构建。
- 发布顺序：本地测试 → 构建 wheel/源码包 → 创建 `v0.1.0` tag → push `main`/tag → 等 CI → 确认双语 Pages → 创建 Release 并上传资产 → 设置仓库 homepage / social preview → 用浏览器复核中英文主页与移动端。
