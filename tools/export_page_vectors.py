"""Export page feature vectors + Python probabilities for Go parity checks.

Usage:
    PYTHONPATH=python python tools/export_page_vectors.py \
      --pages /path/to/candidates_all.jsonl \
      --model model \
      --out /tmp/page_vectors.jsonl \
      --ids 17,145,456,1379

Each output line: {"page_id": 17, "x": [...162...], "prob": 0.97, "status": "list"}
Go side:
    cd go && go run ./cmd/verify ../model/page_status_v4.json /tmp/page_vectors.jsonl
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True)
    ap.add_argument("--model", default=str(ROOT / "model"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", default="")
    args = ap.parse_args()

    os.environ["LIST_EXTRACT_MODEL_DIR"] = args.model
    from list_extract_v4 import ListExtractor
    from list_extract_v4.features import analyze_html, page_vector_v3

    pages = {}
    with open(args.pages, encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            pages[int(p["page_id"])] = p

    ids = [int(x) for x in args.ids.split(",") if x.strip()] or sorted(pages)
    extractor = ListExtractor()
    out = []
    for pid in ids:
        p = pages[pid]
        raw = Path(p["dom_path"]).read_text(errors="ignore")
        analysis = analyze_html(raw, p["url"])
        analysis["page_url"] = p["url"]
        ranked = extractor._rank(analysis)
        x = page_vector_v3(analysis, ranked)
        prob = extractor.page_model.predict_proba(x)[1]
        out.append({
            "page_id": pid,
            "x": x,
            "prob": float(prob),
            "status": "list" if prob >= extractor.threshold else "no_list",
        })

    Path(args.out).write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(out)} vectors to {args.out}")


if __name__ == "__main__":
    main()
