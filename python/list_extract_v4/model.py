"""Pure-Python inference for the exported tree ensemble.

Training uses scikit-learn in ``train_models.py``; runtime only needs this file
and the exported JSON.  Keeping the trees as data (instead of pickles) makes the
extractor portable and auditable: every split is a structural feature, never a
school name or a hand-written threshold.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Iterable


class TreeEnsemble:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.feature_names: list[str] = payload["feature_names"]
        self.classes: list[Any] = payload.get("classes", [0, 1])
        self.trees: list[list[dict[str, Any]]] = payload["trees"]
        self.version: str = payload.get("version", "tree_ensemble")

    def _leaf_probs(self, tree: list[dict[str, Any]], x: list[float]) -> list[float]:
        node = 0
        while True:
            item = tree[node]
            if "p" in item:
                return item["p"]
            f = int(item["f"])
            node = int(item["l"]) if x[f] <= float(item["t"]) else int(item["r"])

    def predict_proba(self, x: list[float]) -> list[float]:
        if len(x) != len(self.feature_names):
            raise ValueError(f"feature length {len(x)} != model {len(self.feature_names)}")
        n_classes = len(self.classes)
        sums = [0.0] * n_classes
        for tree in self.trees:
            probs = self._leaf_probs(tree, x)
            for i, v in enumerate(probs[:n_classes]):
                sums[i] += float(v)
        total = sum(sums) or 1.0
        return [v / total for v in sums]

    def score(self, x: list[float]) -> float:
        probs = self.predict_proba(x)
        if 1 in self.classes:
            return probs[self.classes.index(1)]
        return max(probs)

    def predict(self, x: list[float]) -> Any:
        probs = self.predict_proba(x)
        return self.classes[max(range(len(probs)), key=lambda i: probs[i])]

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.payload, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "TreeEnsemble":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))


def export_forest(model: Any, feature_names: list[str], version: str) -> dict[str, Any]:
    """Export a fitted sklearn RandomForestClassifier to plain nested dicts."""
    trees = []
    for est in model.estimators_:
        t = est.tree_
        nodes: list[dict[str, Any]] = []
        for i in range(t.node_count):
            left = int(t.children_left[i])
            right = int(t.children_right[i])
            if left == -1 and right == -1:
                vals = [float(v) for v in t.value[i][0]]
                total = sum(vals) or 1.0
                nodes.append({"p": [v / total for v in vals]})
            else:
                nodes.append({
                    "f": int(t.feature[i]),
                    "t": float(t.threshold[i]),
                    "l": left,
                    "r": right,
                })
        trees.append(nodes)
    return {
        "version": version,
        "feature_names": feature_names,
        "classes": [c.item() if hasattr(c, "item") else c for c in model.classes_],
        "trees": trees,
        "metadata": {
            "n_estimators": len(trees),
            "max_depth": int(model.max_depth or 0),
            "features": len(feature_names),
            "trained_rows": int(getattr(model, "n_features_in_", 0) or 0),
        },
    }


def sigmoid(z: float) -> float:
    if z >= 0:
        ez = math.exp(-z)
        return 1.0 / (1.0 + ez)
    ez = math.exp(z)
    return ez / (1.0 + ez)


def rank(candidates: Iterable[dict[str, Any]], model: TreeEnsemble, page: dict[str, Any]) -> list[dict[str, Any]]:
    """Score and sort candidates; the feature vector follows the model's schema."""
    from .features import FEATURE_NAMES_V3, feature_vector_v2, feature_vector_v3

    vector = feature_vector_v3 if tuple(model.feature_names) == tuple(FEATURE_NAMES_V3) else feature_vector_v2
    scored = []
    for c in candidates:
        p = model.score(vector(c, page))
        c["model_score"] = round(float(p), 6)
        scored.append((p, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored]
