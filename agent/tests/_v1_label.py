"""V1 人工强度金标:结构半/供给半拆分 + 结构半标注稿生成(2026-10-20 拍板)。

拍板背景:V1 标注"现在标 vs 押后重录波"二选一 → 用户拍板**拆两半**:
- 结构性档位(现在标):判据只依赖 claim 形态与三态金标——
    矛盾态 → "冲突不评分"(分类期望,不进序比较);
    corpus_bound(信封/语料自证)→ 已证实=中(自证)60;待证实=弱(孤证)30
    (附"疑漏报"标记供终审复核——自证条应然已证实)。
  跨 AV 永不返工,与 E2 谓词形态实验同批判读。
- 供给依赖档(押后统一重录波):world 断言"该找到几根"依赖供给侧,
  终审核对链上顺手标(零返工敞口)。

输出:
- 金标与评测/V1强度金标-结构半标注稿-20261020.md(人工终审用)
- 金标与评测/V1强度金标-结构半-draft.json(机器可读旁车;确认后由确认脚本
  把 strength 字段批量并入 golden.json——本工具**不写 golden.json**)

用法:PYTHONUTF8=1 python tests/_v1_label.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from sense2act.credibility import anchor_value, tier_of  # noqa: E402

RULES = json.loads((REPO / "data" / "config" / "ess_rules.json").read_text(
    encoding="utf-8-sig"))
BENCH = REPO / "eval" / "bench"
OUT_DIR = REPO.parent / "金标与评测"


def classify(claim: dict) -> dict:
    """单条拆分+结构半提议档。class ∈ structural|supply。"""
    kind = claim.get("claim_kind", "")
    status = claim.get("golden_status", "")
    if status == "矛盾":
        return {
            "v1_class": "structural", "anchor_name": "冲突",
            "anchor_value": None, "tier": "冲突",
            "basis": "三态金标=矛盾 → 冲突不评分(分类期望,不进序比较)",
        }
    if kind == "corpus":
        if status == "已证实":
            name = "中(自证)"
            val = anchor_value(name, RULES)
            return {
                "v1_class": "structural", "anchor_name": name,
                "anchor_value": val, "tier": tier_of(val, RULES),
                "basis": "语料/信封自证已证实:单忠实根即证'语料这么说',"
                         "非世界断言 → 60",
            }
        # corpus + 待证实:自证条应然已证实,金标待证实多为漏报标记 → 提议带复核旗
        name = "弱(孤证)"
        val = anchor_value(name, RULES)
        return {
            "v1_class": "structural", "anchor_name": name,
            "anchor_value": val, "tier": tier_of(val, RULES),
            "flag": "疑漏报:自证条金标待证实(应然已证实),终审先裁三态再定档",
            "basis": "corpus 待证实+单根(signal_layer 非权威)→ 机械一致为 30;"
                     "⚠ 须先复核三态金标",
        }
    return {
        "v1_class": "supply", "anchor_name": None, "anchor_value": None,
        "tier": None,
        "basis": "world 断言:期望档依赖供给侧(该找到几根/权威源是否收录)"
                 "——押后统一重录波终审时标注",
    }


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    cases = sorted(p for p in BENCH.iterdir()
                   if (p / "golden.json").exists())
    all_rows: list[dict] = []
    lines = [
        "# V1 人工强度金标 · 结构半标注稿(2026-10-20)",
        "",
        "> 拍板:V1 标注拆两半(本稿=结构半,现在终审;供给半押后统一重录波",
        "> 终审时在核对链上顺手标)。提议档由 `tests/_v1_label.py` 机械生成,",
        "> **人工终审前不生效**;确认后 strength 字段批量并入 golden.json",
        "> (加法式,评测器忽略未知字段,照 claim_kind 先例)。",
        "",
        "## 终审判据(结构半,三判据)",
        "",
        "1. **矛盾态 → 冲突**:三态金标=矛盾 ⇒ 期望=冲突不评分(分类期望,"
        "序一致率计算时单列,不进序相关);",
        "2. **corpus 已证实 → 中(自证) 60**:凡'信封载明/线索记载/字段复述'"
        "形态(claim_kind=corpus),语料即证,世界无关;",
        "3. **corpus 待证实 → 弱(孤证) 30 + ⚠ 复核旗**:自证条应然已证实,"
        "金标待证实=疑似漏报标记——**终审先裁三态(改判则回改三态金标),"
        "再按裁后状态取第 2/3 条判据**。",
        "",
        "## 供给半(押后,登记备查)",
        "",
        "world 断言的期望档依赖供给侧('该找到几根/权威源是否收录'),",
        "与 T1/T4 供给侧演化耦合,标注挂在统一重录波终审核对链上(SOP 五处",
        "核对源走完顺手标)。各案 world 条数见文末汇总表。",
        "",
        "---",
        "",
    ]
    summary: list[str] = []
    for cp in cases:
        g = json.loads((cp / "golden.json").read_text(encoding="utf-8-sig"))
        rows = []
        for c in g.get("claims", []):
            r = classify(c)
            row = {
                "case_id": g.get("case_id", cp.name),
                "draft_id": c.get("draft_id"), "text": c.get("text"),
                "golden_status": c.get("golden_status"),
                "claim_kind": c.get("claim_kind"),
                "note": c.get("note", ""),
                **r,
            }
            rows.append(row)
            all_rows.append(row)
        s_rows = [r for r in rows if r["v1_class"] == "structural"]
        p_rows = [r for r in rows if r["v1_class"] == "supply"]
        lines.append(f"## {g.get('case_id', cp.name)}"
                     f"(verified={g.get('verified')},共 {len(rows)} 条:"
                     f"结构 {len(s_rows)}/供给 {len(p_rows)})")
        lines.append("")
        if s_rows:
            lines.append("| draft_id | 金标三态 | 提议档 | tier | 判据/复核旗 "
                         "| claim 文本 | 终审(✓/改) |")
            lines.append("|---|---|---|---|---|---|---|")
            for r in s_rows:
                flag = r.get("flag", "")
                mark = f"⚠ {flag}" if flag else r["basis"]
                text = (r["text"] or "").replace("|", "\\|")[:60]
                lines.append(
                    f"| {r['draft_id']} | {r['golden_status']} "
                    f"| {r['anchor_name']}({r['anchor_value']}) "
                    f"| {r['tier']} | {mark} | {text} | |")
        else:
            lines.append("(结构半 0 条——全案为 world 断言)")
        lines.append("")
        summary.append(f"| {g.get('case_id', cp.name)} | {len(rows)} "
                       f"| {len(s_rows)} | {len(p_rows)} |")

    n_s = sum(1 for r in all_rows if r["v1_class"] == "structural")
    n_p = len(all_rows) - n_s
    n_flag = sum(1 for r in all_rows if r.get("flag"))
    lines += [
        "---", "",
        "## 汇总", "",
        "| 案件 | 总条 | 结构半 | 供给半 |", "|---|---:|---:|---:|",
        *summary,
        f"| **合计** | **{len(all_rows)}** | **{n_s}** | **{n_p}** |", "",
        f"- 结构半含 **{n_flag} 条 ⚠ 疑漏报复核旗**(corpus 待证实)——终审"
        f"先裁三态,再回填档位;",
        "- 序一致率计算口径(待打分器实现时定稿):structural 内"
        "「已证实→档序」参与序比较;冲突=分类一致项单列;⚠ 复核旗条按终审后"
        "三态归类。",
    ]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_md = OUT_DIR / "V1强度金标-结构半标注稿-20261020.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    draft = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "protocol": "V1 拆两半拍板(2026-10-20):结构半现在终审,供给半押后重录波",
        "claims": all_rows,
    }
    out_json = OUT_DIR / "V1强度金标-结构半-draft.json"
    out_json.write_text(json.dumps(draft, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(f"拆分完成:共 {len(all_rows)} 条 = 结构半 {n_s}"
          f"(含 ⚠ 复核旗 {n_flag})+ 供给半 {n_p}")
    print(f"  标注稿: {out_md}")
    print(f"  机器旁车: {out_json}")
    print("  golden.json 未动(终审确认后批量并入 strength 字段)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
