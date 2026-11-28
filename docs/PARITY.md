# Go / Python 对拍

分三层，不要混。

## 第一层：模型推理

Python 导出真实页面的 162 维特征向量和 `P(list)`，Go 读同一份 `page_status_v4.json` 打分。

```bash
PYTHONPATH=python python tools/export_page_vectors.py \
  --pages /path/to/candidates_all.jsonl \
  --model model \
  --out /tmp/page_vectors.jsonl \
  --ids 17,145,456,1379,1422

cd go
go run ./cmd/verify ../model/page_status_v4.json /tmp/page_vectors.jsonl
```

判定标准：`max|go-python| <= 1e-12`。

已测：20 个真实页面，`checked=20 bad=0`，最大差值 `0.000000000000`。

## 第二层：特征层

Go 从 HTML 自己算 134/162 维，不读 Python 导出的向量。要求：

- 同一份 HTML、同一 URL；
- 候选集合、候选顺序、每个特征值逐项对齐；
- 页面向量逐项对齐；
- 最终 `status`、`main.selector`、`entries` 对齐。

对拍集：全量 **1820** 页，来自 `data_v4/candidates_all.jsonl` 的本地 DOM。

Go 批处理：

```bash
cd go
go build -o /tmp/le_batch ./cmd/batch
/tmp/le_batch ../model /path/to/candidates_all.jsonl > /tmp/go_batch_all.jsonl
```

Python 批处理用同一份 `candidates_all.jsonl` 和 DOM，逐页调用 `ListExtractor.extract_html()`，输出 `status/page_status/production/main_n/entries/candidates`。

当前结果（2026-11-28，Go 1.27.1 darwin/arm64，Python 3.9）：

| 字段 | 一致页数 | 差异 |
|---|---:|---|
| `status` | 1820 / 1820 | 0 |
| `page_status` | 1820 / 1820 | 0 |
| `production.action` | 1820 / 1820 | 0 |
| `main_n` | 1820 / 1820 | 0 |
| `entries` 条数 | 1820 / 1820 | 0 |
| `list_prob` | 1811 / 1820 | 9 页小数差，最大 0.0129 |
| `top_prob` | 1801 / 1820 | 19 页小数差，最大 0.0923 |
| `main_selector` | 1819 / 1820 | 1627 祖先路径不同 |
| 候选总数 | 1816 / 1820 | 4 页不同 |
| top10 候选条数 | 1817 / 1820 | 3 页不同 |

### 数值残差

`list_prob` 9 页：

```text
157 0.9957 -> 0.9971
183 0.9558 -> 0.9586
416 0.0458 -> 0.0472
678 0.9943 -> 0.9872
862 0.9900 -> 0.9914
1282 0.0729 -> 0.0730
1461 0.9858 -> 0.9843
1505 0.9258 -> 0.9129
1819 0.0729 -> 0.0730
```

`top_prob` 19 页有差异，多数 ≤0.01；最大是 1505：Python `0.8627`，Go `0.7704`。差异集中在候选文本或畸形 HTML 解析树，不是特征公式本身的问题。

### 候选生成残差

候选总数（Python -> Go）：

```text
11   8  -> 11
678  16 -> 8
1214 18 -> 16
1627 7  -> 8
```

top10 候选条数：

```text
11   8  -> 10
678  10 -> 8
1627 7  -> 8
```

其余 1816 页候选总数完全一致。差异来源是 libxml2 与 `x/net/html` 对不闭合标签、表格嵌套、错误嵌套的恢复树不同；Go 的解析树少了/多了候选节点。

### 1627 selector

```text
Python: tr > td > table.winstyle50621 > tbody
Go:     td > p > table.winstyle50621 > tbody
```

两者指向同一个 `tbody`，`main_n` 和 entries 条数一致；只是祖先路径的字符串不同。

## 第三层：条目内容

全量 1820 页共 **14227** 条 entries，逐条比较：

- `title`、`date`、`year`、`kw`、`detail`、`external`、`link_mode`、`link_status`：**14227 / 14227 全部一致**。
- `url` 字符串有 4 页不同（460、841、1117、91），全部是 URL 规范化差异：Python 有时保留原文的 `%E4...`，有时保留中文；Go 统一做了百分号编码/还原。指向同一资源，不做强行改写。
- 容器 `main_n` 全量一致，`main_selector` 仅 1627 字符串不同。

## 结论

生产决策相关的 `status`、`page_status`、`production.action`、`main_n`、entries 条数，1820 页全部 0 差异。数值层和候选层的少量残差已定位到 HTML 解析器容错差异，不用规则或阈值补丁掩盖。

是否把当前数字作为最终验收标准，取决于是否要求 `list_prob/top_prob` 也逐位为 0；如果要追到 0，下一步只能统一 HTML 解析器（例如 Go 侧换成与 libxml2 行为一致的解析实现），而不是改特征公式。
