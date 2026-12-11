# -*- coding: utf-8 -*-
"""E2 谓词形态标注离线实验(2026-10-22;《待跑实验清单》【B】=手术包件 4 硬闸门)。

现状:live 标注待 .env key(本会话无 key),已完成离线可做的全部:
- 测试集+预注册预期=eval/predicate_e2/case_set.json(25 条:11 构造正+
  7 真实 live 正[c10/c14/tender_medical_ai C1-C4]+6 构造负+2 真实负);
- blocklist **基线混淆矩阵**(本脚本零 key 即刻可出)=标注器的对比靶子;
- S1B_PROMPT 扩展草案(下文)与评测逻辑就绪,标注 json 一到即跑分。

S1B_PROMPT 扩展草案(件 4 谓词形态标注,三字段):
    在 S1b 拆条输出中为每条 claim 附加 predicate_form:
    {
      "beyond_single_doc": true/false,   // 该断言的核实是否必须超出任何
                                         // 单份文件(比较/趋势/持续性/跨主体/
                                         // 合取/依赖类 ⇒ true;字段复述/单证
                                         // 可证事实 ⇒ false)
      "predicate_type": "comparison|dependency|persistence|cross_entity|
                         conjunction|self_contained",
      "grounding_quotes": ["触发该判断的原文片段"]   // 引文锚点,代码验票用
    }
    纪律(方案 §十一):代码验票(引文锚点子串闸+封闭枚举,失败回退
    blocklist 永不 fail-open)+加法保守合并(blocklist∨LLM 只能加拦)。

用法:
    python tests/_e2_predicate.py                # 出 blocklist 基线混淆矩阵
    python tests/_e2_predicate.py --annotations <标注.json>   # live 标注到达后跑分
        # 标注 json 形态: [{"id": "p01", "beyond_single_doc": true}, ...]
"""
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parent.parent
CASE_SET = ROOT / "eval" / "predicate_e2" / "case_set.json"
RULES = ROOT / "data" / "config" / "credibility_rules.json"


def confusion(name: str, pred: dict, cases: list) -> dict:
    tp = sum(1 for c in cases if pred[c["id"]] and c["expected_beyond"])
    fp = sum(1 for c in cases if pred[c["id"]] and not c["expected_beyond"])
    fn = sum(1 for c in cases if not pred[c["id"]] and c["expected_beyond"])
    tn = sum(1 for c in cases if not pred[c["id"]] and not c["expected_beyond"])
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {"name": name, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(precision, 3), "recall": round(recall, 3)}


def main() -> int:
    cs = json.load(open(CASE_SET, encoding="utf-8"))["cases"]
    blocklist = json.load(open(RULES, encoding="utf-8-sig"))[
        "single_source_exception_blocklist"]
    bl_pred = {c["id"]: any(p in c["text"] for p in blocklist) for c in cs}

    print(f"[E2] 测试集 {len(cs)} 条(正 {sum(c['expected_beyond'] for c in cs)}"
          f"/负 {sum(1 for c in cs if not c['expected_beyond'])})")

    rows = [confusion("ss_blocklist(子串基线)", bl_pred, cs)]

    ann_path = None
    if "--annotations" in sys.argv:
        ann_path = pathlib.Path(sys.argv[sys.argv.index("--annotations") + 1])
    if ann_path and ann_path.exists():
        doc = json.load(open(ann_path, encoding="utf-8"))
        items = (doc["annotations"] if isinstance(doc, dict)
                 and "annotations" in doc else
                 doc["case_set"] if isinstance(doc, dict) else doc)
        ann = {a["id"]: bool(a["beyond_single_doc"]) for a in items}
        missing = [c["id"] for c in cs if c["id"] not in ann]
        if missing:
            print(f"[E2] 标注缺条目: {missing}")
            return 1
        rows.append(confusion("predicate_form 标注器", ann, cs))
        merged_pred = {c["id"]: bl_pred[c["id"]] or ann[c["id"]] for c in cs}
        rows.append(confusion("合并(blocklist∨标注=加法保守)", merged_pred, cs))
        # ---- 判据 3:同义改写稳定性(改写标注须与原句一致全 true) ----
        rw = doc.get("rewrites") or []
        if rw:
            by_parent: dict[str, list[bool]] = {}
            for a in rw:
                by_parent.setdefault(a["parent_id"], []).append(
                    bool(a["beyond_single_doc"]))
            stable = sum(1 for vals in by_parent.values() if all(vals))
            print(f"\n[E2] 判据 3(同义改写稳定):{stable}/{len(by_parent)} "
                  f"个正样本的全部改写标注一致(true)"
                  f" = {stable / len(by_parent):.3f}")
            bad = [pid for pid, vals in by_parent.items() if not all(vals)]
            if bad:
                print(f"[E2] 不稳定正样本: {bad}")

    print(f"\n{'判定器':<28}{'TP':>4}{'FP':>4}{'FN':>4}{'TN':>4}"
          f"{'查准':>8}{'查全':>8}")
    for r in rows:
        print(f"{r['name']:<28}{r['tp']:>4}{r['fp']:>4}{r['fn']:>4}{r['tn']:>4}"
              f"{r['precision']:>8.3f}{r['recall']:>8.3f}")

    base = rows[0]
    print(f"\n[E2] 判据靶子:标注器须 查全≫{base['recall']}(抓 C3/C4/c14 型"
          f"无触发词真 beyond)且 查准≥{base['precision']}(不塌);"
          f"判据 3 走改写集验票(test_predicate_stability 预注册位)。")
    if len(rows) == 1:
        print("[E2] live 标注未跑(无 key)——硬闸门判定挂账;"
              "标注到达后:python tests/_e2_predicate.py --annotations <json>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
