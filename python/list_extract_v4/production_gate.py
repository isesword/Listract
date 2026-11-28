"""生产运行层的决策分流，不改变 `list_extract` 的模型判定。

模型仍然输出 `list / no_list`。本模块只把结果映射成三种生产动作：

- `fast_list`：高置信 list，走快速采集；
- `review`：低置信或有质量风险，进人工/抽样复核；
- `slow_no`：no_list 不删除任务，只降优先级、低频重扫。

这样 FP 不会直接入库，FN 不会直接丢学校；模型本身的阈值和状态不变。
"""
from __future__ import annotations

from typing import Any

AUTO_LIST_MIN_PROB = 0.60
AUTO_NO_MAX_PROB = 0.20


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def production_decision(result: dict[str, Any]) -> dict[str, Any]:
    """把单个 `extract_html` 结果映射为生产动作。

    入参就是 `ListExtractor.extract_html()` 的返回 dict；不修改原结果。
    """
    status = str(result.get("status") or "no_list")
    prob = _f(result.get("list_prob"))
    entries = result.get("entries") or []
    reasons: list[str] = []

    if status == "list":
        if not entries:
            reasons.append("list_without_entries")
        if prob < AUTO_LIST_MIN_PROB:
            reasons.append("low_list_confidence")
        if any(str(e.get("link_status") or "") == "no_href" for e in entries):
            reasons.append("has_text_only_entry")
        if reasons:
            return {
                "action": "review",
                "queue": "review",
                "reasons": reasons,
                "auto_status": status,
                "list_prob": round(prob, 4),
            }
        return {
            "action": "fast_list",
            "queue": "fast",
            "reasons": [],
            "auto_status": status,
            "list_prob": round(prob, 4),
        }

    # no_list 只代表“当前模型判否”，不等于“永远没有列表”。
    # 低置信 no 仍然进复核；高置信 no 也只降级重扫，不删除学校。
    if prob > AUTO_NO_MAX_PROB:
        reasons.append("no_list_above_auto_no_band")
        return {
            "action": "review",
            "queue": "review",
            "reasons": reasons,
            "auto_status": status,
            "list_prob": round(prob, 4),
        }
    return {
        "action": "slow_no",
        "queue": "slow",
        "reasons": ["no_list_retry_not_delete"],
        "auto_status": status,
        "list_prob": round(prob, 4),
    }


def input_health(result: dict[str, Any]) -> list[str]:
    """采集层应关注的输入质量标记，不参与模型判定。"""
    flags: list[str] = []
    if not (result.get("candidates") or []):
        flags.append("no_structural_candidates")
    if any(str(e.get("link_status") or "") == "no_href" for e in result.get("entries") or []):
        flags.append("text_only_entries_no_href")
    if not result.get("url"):
        flags.append("missing_page_url")
    return flags
