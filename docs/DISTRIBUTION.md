# 分发与内置模型

Listract 的目标是**开箱即用**：Python wheel 和 Go 二进制都不需要使用者再下载 `model/`。

## Python

公开包已发布到 PyPI：[`listract`](https://pypi.org/project/listract/)。

```bash
pip install listract
```

`python/listract/model/` 会作为 package data 打进 wheel。安装后：

```python
from listract import ListExtractor

extractor = ListExtractor()   # 自动加载 wheel 内模型
```

不需要设置 `LIST_EXTRACT_MODEL_DIR`。只有要换自定义模型时才设置：

```bash
export LIST_EXTRACT_MODEL_DIR=/path/to/custom/model
```

构建：

```bash
cd python
python -m pip wheel . --no-deps -w dist
```

产物示例：`dist/listract-0.1.1-py3-none-any.whl`。

验证 wheel 是否带模型：

```bash
unzip -l dist/listract-0.1.1-py3-none-any.whl | grep 'listract/model'
```

正常应看到 `ranker_v4.json`、`page_status_v4.json`、`policy_v4.json`、`MANIFEST.json`。

## Go

`go/model/` 通过 `go:embed` 编译进二进制：

```go
import listract "github.com/isesword/Listract/go"

ext, err := listract.LoadEmbedded()
```

不需要 `LoadExtractor("model")`，也不需要随二进制分发模型目录。代价是二进制体积增加约 8MB。

需要外置模型时仍可使用：

```go
ext, err := listract.LoadExtractor("model")   // 显式目录
ext, err := listract.LoadExtractor("")       // 空字符串 = 内嵌模型
```

构建：

```bash
cd go
go build -o dist/listract-extract ./cmd/extract
```

此时 `dist/listract-extract` 可以在没有 `model/` 的目录中运行。

## 仓库内的模型镜像

根 `model/` 是唯一源，但发布物需要自带模型，所以仓库有两份生成镜像：

```text
model/                        唯一源
python/listract/model/        Python wheel package data
go/model/                     Go go:embed 输入
```

修改根模型后同步：

```bash
python tools/sync_model.py
python tools/sync_model.py --check
```

`--check` 会校验三处的 sha256；发布前必须通过。

## 发布包应该包含

```text
Listract-v0.1.1/
├── README.md
├── README.zh-CN.md
├── AGENT.md
├── CITATION.cff
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── model/                    根模型，供源码运行与审计
├── python/
│   ├── listract/model/       内置模型
│   └── ...
├── go/
│   ├── model/                内置模型
│   └── ...
├── docs/
│   ├── index.html            English GitHub Pages 主页
│   ├── zh/index.html         中文 GitHub Pages 主页
│   └── assets/               主页静态资源
├── .github/workflows/         CI 与 Pages
├── LICENSE
└── tools/
```

源码包同时保留根 `model/`，是为了审计和自定义模型；wheel 与 Go 二进制各自使用自己的内置镜像，不依赖根目录。

## 发布前检查

```bash
python tools/sync_model.py --check

cd python
python -m unittest discover -s tests -v

cd ../go
go test ./...
go vet ./...

cd ../python
python -m pip wheel . --no-deps -w dist
unzip -l dist/listract-*.whl | grep 'listract/model'
```

Go 侧至少确认 `TestLoadEmbedded` 通过；该测试不读取仓库外部模型。

## Go module 路径

`go.mod` 的 module 是 `github.com/isesword/Listract/go`，包名是 `listextract`。公开仓库发布后，用户可以用：

```bash
go get github.com/isesword/Listract/go
```

模型已内嵌，Go module 用户不需要额外下载模型。
