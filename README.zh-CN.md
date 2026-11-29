<p align="right"><a href="README.md">English</a> · <b>简体中文</b></p>

# Listract（列析）

<p align="center">
  <a href="https://isesword.github.io/Listract/">
    <img src="docs/assets/social-preview.png" alt="Listract（列析）— 面向 Python 与 Go 的结构化列表抽取" width="100%">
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
  <a href="https://isesword.github.io/Listract/zh/">中文主页</a> ·
  <a href="https://isesword.github.io/Listract/">English site</a> ·
  <a href="https://pypi.org/project/listract/">PyPI</a> ·
  <a href="docs/PARITY.md">对拍报告</a> ·
  <a href="docs/DISTRIBUTION.md">分发说明</a> ·
  <a href="docs/MODEL_CONTRACT.md">模型契约</a>
</p>

> 跨语言、可复现的网页列表结构抽取引擎。

**Listract = List + Extract**。中文名「列析」：列是列表，析是解析。

当前公开发行版本是 **0.1.1**；底层抽取模型仍保留内部版本 **v4.3**。

## 看它跑一遍

真实抓取一个页面：`curl` 下载 **1 份 HTML**，Listract 找到 **1 个主 `<ol>`**，返回 **19 个 `<li>` 条目**。

<p align="center">
  <img src="docs/assets/listract-demo.gif" alt="终端演示：curl 下载一份 HTML，ListExtractor 打印 status、selector 和条目" width="900">
</p>

它解决的不是“某一家网站怎么抓”，而是更底层的一件事：**给定任意一份 HTML，判断页面主内容是不是列表，找出主列表容器，清洗条目，并给出可执行的生产分流建议**。

## 为什么需要它

传统列表抽取通常依赖站点模板、CSS 选择器或人工规则。站点一改版，规则就失效；站点一多，维护成本不可控。

Listract 把“列表”的结构信号变成模型问题：

- **候选级排序**：从 DOM 中生成结构候选，用 134 维特征排序，找出最像主列表的容器。
- **页面级判定**：用 162 维页面特征判断整页是 `list` 还是 `no_list`，避免把文章页、导航页、筛选页误判成列表。
- **容器融合**：模型分与结构分按 0.75 / 0.25 融合，兼顾语义判断和结构稳定性。
- **条目清洗**：统一处理标题、URL、日期、年份、关键词、详情页、外链等字段。
- **生产分流**：输出 `fast_list`、`review`、`slow_no`，让高置信结果直接走快链路，模糊结果进入人工或慢链路。

它不追求“一个选择器打天下”，而是把列表识别拆成可测试、可对拍、可解释的多层决策。

## 设计原则

**1. 模型即数据**

模型不是代码里的硬编码阈值，而是仓库里的 JSON：特征名、树结构、叶节点概率、校准点全部可审计。运行时只做解释，不把规则藏进实现。

**2. 两套实现，一个契约**

Python 和 Go 各自解析 DOM、计算特征、遍历树，不互相调用。两边共用同一份 `model/`，用同一套 JSON 契约约束行为。

代价是要维护两套实现；收益是 Python 可以快速迭代，Go 可以嵌入高吞吐链路，而两者结果可以逐页对拍。

**3. 结构优先，模板退后**

不维护站点白名单，不为某一家网站写 selector 补丁。模型判错时，优先检查特征和解析树，而不是加一条规则把错误盖住。

**4. 生产可解释**

结果不只有 `list / no_list`，还包含概率、主容器、条目、生产动作和输入健康标记，便于上游决定“直接入库”还是“转人工复核”。

## 架构

<p align="center">
  <img src="docs/assets/architecture.svg" alt="Listract 架构图，由 Mermaid 渲染" width="600">
</p>

上图由下方 Mermaid 源码渲染；GitHub Pages 主页会直接渲染同一份 Mermaid。

<details>
<summary>Mermaid 源码</summary>

```mermaid
flowchart TB
  A["原始 HTML + URL"] --> B["DOM 解析"]
  B --> C["候选生成"]
  C --> D["134 维候选特征"]
  C --> E["162 维页面特征"]
  D --> F["候选排序器 · 700 树"]
  E --> G["页面模型 · 700 树"]
  F --> H["Top-K 候选"]
  G --> I["list / no_list"]
  H --> J["主容器融合<br/>0.75 模型 + 0.25 结构分"]
  I --> J
  J --> K["条目清洗 + URL 规范化"]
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

## 两个运行时

| 运行时 | 定位 | DOM 解析 | 模型 |
|---|---|---|---|
| Python | 离线批处理、实验、点击展开 | lxml | 同一份 JSON |
| Go | 在线/高吞吐、嵌入式调用 | `x/net/html` | 同一份 JSON |

Python 侧还包含抓取、点击展开、分页/manifest、条目更新 diff 等外围能力；Go 侧聚焦核心抽取链路，HTML 由调用方传入，不负责发 HTTP 请求。

## 快速开始

### Python

```bash
pip install listract
```

```python
from listract import ListExtractor

extractor = ListExtractor()
result = extractor.extract_html(raw_html, page_url)

print(result["status"])                 # list / no_list
print(result["main"]["selector"])       # 主列表容器
print(len(result["entries"]))           # 清洗后的条目
print(result["production"]["action"])   # fast_list / review / slow_no
```

`ListExtractor()` 默认加载 wheel 内 `listract/model/`，不需要单独下载模型。只有要换自定义模型时，才设置 `LIST_EXTRACT_MODEL_DIR`。

`list_extract_v4` 是 v4 运行时包名，继续保留；`listract` 是对外门面，二者指向同一套实现。

### Go

在你的 Go module 中引入：

```bash
go get github.com/isesword/Listract/go
```

跑仓库自带示例：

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

`LoadEmbedded()` 加载编译进二进制的 JSON 模型，二进制可以直接分发；需要外置模型时用 `LoadExtractor("model")` 或 `LoadExtractor("")`（空字符串同样走内嵌模型）。

Go 的模块标识是 `github.com/isesword/Listract/go`，包名保持 `listextract`；对外 API 与模块路径解耦。

## 输出契约

| 字段 | 含义 |
|---|---|
| `status` | 最终业务状态：`list` / `no_list` |
| `page_status` | 页面模型的原始状态 |
| `list_prob` | 页面为列表的概率 |
| `top_prob` | 主候选的模型概率 |
| `main` | 主容器：selector、条目数、模型分、结构分 |
| `entries` | 清洗后的条目数组 |
| `production.action` | `fast_list` / `review` / `slow_no` |
| `input_health` | 输入健康标记：空 DOM、无候选、文本过少等 |

条目字段包括 `title`、`url`、`date`、`year`、`kw`、`detail`、`external`、`link_mode`、`link_status`。

## 模型

`model/` 是唯一模型源：

| 文件 | 用途 | 特征 | 树 | 节点 |
|---|---|---:|---:|---:|
| `ranker_v4.json` | 候选排序 | 134 | 700 | 167,336 |
| `page_status_v4.json` | 页面判定 | 162 | 700 | 50,130 |
| `policy_v4.json` | 阈值与校准 | - | - | - |

模型总大小约 **8.4MB**，Go 加载约 **85ms**，解析后内存约 **23MB**；单候选打分约 4.8µs，单页模型打分约 6.6µs。

模型文件的大小、sha256、维度、树数记录在 `model/MANIFEST.json`。发布前两边都必须校验。

根目录 `model/` 是唯一源；为了让分发包开箱即用，仓库里有两份**生成镜像**：

- `python/listract/model/`：Python wheel 的 package data；
- `go/model/`：Go `go:embed` 的编译输入。

修改模型后运行：

```bash
python tools/sync_model.py
python tools/sync_model.py --check
```

不要把镜像当第二份手工维护的模型；只改根目录，再同步。

Python wheel 与 Go 二进制的具体打包、验证方式见 [`docs/DISTRIBUTION.md`](docs/DISTRIBUTION.md)。

## 质量基线

全量 1820 页、同一份 DOM、同一 URL、同一份 JSON 模型对拍：

| 指标 | 结果 |
|---|---:|
| `status` / `page_status` | 1820 / 1820 一致 |
| `production.action` | 1820 / 1820 一致 |
| `main_n` | 1820 / 1820 一致 |
| entries 条数 | 1820 / 1820 一致 |
| entries 非 URL 字段 | 14227 / 14227 条一致 |
| `list_prob` | 1811 / 1820，最大差 0.0129 |
| `top_prob` | 1801 / 1820，最大差 0.0923 |
| `main_selector` | 1819 / 1820，仅 1627 祖先路径不同 |

生产决策相关字段全部 0 差异。剩余差异集中在 libxml2 与 `x/net/html` 对畸形 HTML 的容错解析，以及少量 URL 字符串规范化；没有用规则或阈值补丁掩盖。完整方法与差异页清单见 [`docs/PARITY.md`](docs/PARITY.md)。

## 仓库结构

```text
Listract/
├── model/                     JSON 模型与清单
├── python/
│   ├── listract/              对外门面 + 内置模型
│   ├── list_extract_v4/       v4 Python 运行时
│   └── tests/                 模型契约、生产分流、门面测试
├── go/                        Go 运行时与命令入口
│   ├── embed.go                go:embed 内置模型
│   ├── model/                 内嵌模型镜像
│   ├── model.go               JSON 树推理
│   ├── candidate.go           候选生成
│   ├── features.go            134 / 162 维特征
│   ├── extractor.go           排序与页面状态
│   ├── extract.go             容器、条目、生产分流
│   └── cmd/                   extract / batch / features / bench / verify
├── .github/
│   ├── workflows/              CI 与 GitHub Pages 自动发布
│   └── ISSUE_TEMPLATE/         结构化 issue 表单
├── docs/
│   ├── assets/                 主页样式、Logo、社交预览图
│   ├── index.html              English GitHub Pages 主页
│   ├── zh/index.html           中文 GitHub Pages 主页
│   ├── DISTRIBUTION.md         内置模型与分发方式
│   ├── MODEL_CONTRACT.md      JSON 模型契约
│   └── PARITY.md              全量对拍方法与结果
├── tools/
│   ├── export_page_vectors.py Python 特征向量导出
│   └── sync_model.py          根模型同步到 Python / Go 镜像
├── AGENT.md                    给后续 AI 与工程协作者的仓库工作约定
├── CITATION.cff                GitHub 引用元数据
├── CODE_OF_CONDUCT.md          社区行为准则
├── CONTRIBUTING.md             贡献指南
├── SECURITY.md                 安全策略
├── README.zh-CN.md             中文 README
└── LICENSE                     MIT
```

## 边界

- 不做 HTTP 服务，不做 Go 调 Python，不做 CGO 嵌 CPython。
- Go 核心库不抓网页；HTML 由上游传入。需要点击展开时，由上游传入 `clickLinks`。
- 不维护站点白名单、host 规则或 selector 补丁。
- Python 的 `click_resolver`、`fetch`、`manifest`、`update` 暂未移植到 Go；这是当前明确的边界，不是遗漏。

## 开发与验证

```bash
# Python
PYTHONPATH=python python -m unittest discover -s python/tests -v

# Go
cd go
go test ./...
go vet ./...
```

全量批处理与对拍方法见 [`docs/PARITY.md`](docs/PARITY.md)。改模型、改特征或改 API 前，先读 [`AGENT.md`](AGENT.md) 和 [`docs/MODEL_CONTRACT.md`](docs/MODEL_CONTRACT.md)。

## GitHub 展示

- **双语主页**：英文 `/`、中文 `/zh/`，由 GitHub Pages 自动发布。
- **Mermaid 架构图**：README 展示由 Mermaid 渲染的 SVG，源码收在 details 折叠块；主页直接渲染同一份 Mermaid。
- **Release**：`v0.1.1` 附带 wheel、源码包和双语说明。
- **CI**：Python 3.9 / 3.12、Go test/vet/build、wheel 内置模型断言。
- **社区健康文件**：issue 表单、PR 模板、安全策略、贡献指南。
- **引用**：`CITATION.cff` 让 GitHub 显示 “Cite this repository”。

## 许可证

MIT。可以商用、修改、分发；保留版权与许可声明即可。模型 JSON 随代码一同分发。
