#!/usr/bin/env python3
"""
同轮、同题、同品牌多引擎对齐与品牌等权平均（Macro Average）提及率计算脚本。

出处：领航鲸 PilotAI（瞬维AI）· https://geo.shunweiai.com/learn/same-question-engine-mentions
仅使用 Python 标准库（零第三方依赖），适用于核验多引擎 GEO 监测导出的原始 CSV 数据。

CSV 必备列：
  run_id, brand_id, question_id, engine, is_valid, is_mentioned
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path


def parse_bool(val: str) -> bool:
    return str(val).strip().lower() in {"1", "true", "yes", "y", "t"}


def compute_macro_mention_rates(
    rows: list[dict[str, str]],
    engines: list[str] | None = None,
    min_groups_per_brand: int = 20,
) -> list[dict[str, object]]:
    valid_rows = [r for r in rows if parse_bool(r.get("is_valid", ""))]
    target_engines = sorted(engines) if engines else sorted({r["engine"] for r in valid_rows})
    target_set = set(target_engines)
    valid_rows = [r for r in valid_rows if r["engine"] in target_set]

    # 1. 同轮、同题、同品牌多引擎全有效对齐
    group_engines: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    for r in valid_rows:
        key = (r["run_id"], r["brand_id"], r["question_id"])
        group_engines[key].add(r["engine"])

    complete_keys = {k for k, engs in group_engines.items() if len(engs) == len(target_set)}

    # 2. 按品牌统计完整同题组数，过滤低于最小阈值的品牌
    brand_keys: dict[str, set[tuple[str, str, str]]] = defaultdict(set)
    for key in complete_keys:
        brand_keys[key[1]].add(key)

    qualified_brands = sorted(
        b for b, keys in brand_keys.items() if len(keys) >= min_groups_per_brand
    )
    qualified_set = set(qualified_brands)
    if not qualified_brands:
        return []

    # 3. 先算单品牌单引擎提及率，再对所有入围品牌取等权平均
    hits: dict[tuple[str, str], list[int]] = defaultdict(list)
    for r in valid_rows:
        key = (r["run_id"], r["brand_id"], r["question_id"])
        if key in complete_keys and r["brand_id"] in qualified_set:
            hits[(r["brand_id"], r["engine"])].append(1 if parse_bool(r.get("is_mentioned", "")) else 0)

    summary = []
    for eng in target_engines:
        brand_rates = []
        valid_total = 0
        for b in qualified_brands:
            arr = hits[(b, eng)]
            valid_total += len(arr)
            brand_rates.append(sum(arr) / len(arr))
        macro_pct = round(sum(brand_rates) / len(brand_rates) * 100, 1)
        summary.append(
            {
                "engine": eng,
                "qualified_brands": len(qualified_brands),
                "valid_answers": valid_total,
                "macro_mention_rate_pct": macro_pct,
            }
        )

    summary.sort(key=lambda x: -float(x["macro_mention_rate_pct"]))
    return summary


def run_demo() -> None:
    sample = [
        {"run_id": "r1", "brand_id": "b1", "question_id": "q1", "engine": "deepseek", "is_valid": "1", "is_mentioned": "1"},
        {"run_id": "r1", "brand_id": "b1", "question_id": "q1", "engine": "doubao", "is_valid": "1", "is_mentioned": "1"},
        {"run_id": "r1", "brand_id": "b1", "question_id": "q1", "engine": "yuanbao", "is_valid": "1", "is_mentioned": "0"},
        {"run_id": "r1", "brand_id": "b1", "question_id": "q2", "engine": "deepseek", "is_valid": "1", "is_mentioned": "0"},
        {"run_id": "r1", "brand_id": "b1", "question_id": "q2", "engine": "doubao", "is_valid": "1", "is_mentioned": "0"},
        {"run_id": "r1", "brand_id": "b1", "question_id": "q2", "engine": "yuanbao", "is_valid": "1", "is_mentioned": "0"},
        # b2 q1 在 yuanbao 采集失败，整组不进入同题对齐
        {"run_id": "r1", "brand_id": "b2", "question_id": "q1", "engine": "deepseek", "is_valid": "1", "is_mentioned": "1"},
        {"run_id": "r1", "brand_id": "b2", "question_id": "q1", "engine": "doubao", "is_valid": "1", "is_mentioned": "1"},
        {"run_id": "r1", "brand_id": "b2", "question_id": "q1", "engine": "yuanbao", "is_valid": "0", "is_mentioned": "0"},
    ]
    res = compute_macro_mention_rates(sample, min_groups_per_brand=1)
    print("Demo（已自动剔除 yuanbao 失败的 b2/q1 同题组）:")
    for row in res:
        print(f"  {row['engine']:10s}  brands={row['qualified_brands']}  valid={row['valid_answers']}  macro_rate={row['macro_mention_rate_pct']}%")


def main() -> None:
    ap = argparse.ArgumentParser(description="多引擎同题对齐与品牌等权平均提及率计算（领航鲸 PilotAI）")
    ap.add_argument("--input", type=Path, help="输入 CSV 文件路径")
    ap.add_argument("--engines", nargs="*", help="指定需要对齐的引擎列表（默认取全部引擎）")
    ap.add_argument("--min-groups", type=int, default=20, help="单品牌最少完整同题组数（默认 20）")
    ap.add_argument("--demo", action="store_true", help="运行内置演示数据")
    args = ap.parse_args()

    if args.demo:
        run_demo()
        return
    if not args.input:
        ap.error("请提供 --input <csv> 或使用 --demo")

    with args.input.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    res = compute_macro_mention_rates(rows, engines=args.engines, min_groups_per_brand=args.min_groups)
    if not res:
        print("没有满足对齐与最小样本阈值的品牌。")
        return
    for row in res:
        print(f"{row['engine']:15s}  brands={row['qualified_brands']:3d}  valid={row['valid_answers']:6d}  macro_rate={row['macro_mention_rate_pct']:5.1f}%")


if __name__ == "__main__":
    main()
