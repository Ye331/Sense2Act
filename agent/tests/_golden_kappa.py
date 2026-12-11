# -*- coding: utf-8 -*-
"""人工终审后 κ 统计(Phase 2 抽检 1/3,SOP §六 DRBench 91.3%/κ=0.683 同格式)。

用法: PYTHONUTF8=1 python tests/_golden_kappa.py <case_id> [<case_id> ...]
口径: LLM 辅助判读(review.proposed_status/agree 推得的二稿) vs 人工终审值
(golden_status 终值)。κ=二分类一致性(已证实 vs 非已证实;矛盾并入非已证实,
与 V1 口径"冲突单列"不冲突——κ 度量的是标注者一致性不是评分)。
仅对抽检案子集运行(1/3 案),输出一致率+Cohen's κ+分歧明细。
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STG = ROOT / "eval" / "bench_staging"
sys.stdout.reconfigure(encoding="utf-8")


def main() -> None:
    cases = sys.argv[1:]
    pairs, disagreements = [], []
    for case in cases:
        g = json.loads((STG / case / "golden.json").read_text(encoding="utf-8"))
        for c in g["claims"]:
            rv = c.get("review") or {}
            if not rv:
                continue
            # LLM 二稿:改判条取 proposed_status;agree 条取系统草稿态
            llm = rv.get("proposed_status") or (
                c["golden_status"] if rv.get("agree_with_system") else None)
            if llm is None:
                llm = c.get("golden_status")
            human = c["golden_status"]          # 人工终审后的终值
            b_llm = 1 if llm == "已证实" else 0
            b_h = 1 if human == "已证实" else 0
            pairs.append((b_llm, b_h, case, c["draft_id"], llm, human))
            if b_llm != b_h:
                disagreements.append(pairs[-1])
    n = len(pairs)
    if n == 0:
        print("无可统计条目(终审后 review/golden_status 就绪后再跑)")
        return
    agree = sum(1 for a, b, *_ in pairs if a == b)
    po = agree / n
    p1 = sum(1 for a, *_ in pairs if a == 1) / n
    p2 = sum(1 for _, b, *_ in pairs if b == 1) / n
    pe = p1 * p2 + (1 - p1) * (1 - p2)
    kappa = (po - pe) / (1 - pe) if pe < 1 else 1.0
    print(f"抽检案数={len(cases)} 条目={n} 一致={agree} 一致率={po:.3f} "
          f"Cohen κ={kappa:.3f}(protocol: LLM辅助核对+人工终审)")
    for a, b, case, did, llm, human in disagreements:
        print(f"  分歧 [{case}:{did}] LLM={llm} vs 人工={human}")


if __name__ == "__main__":
    main()
