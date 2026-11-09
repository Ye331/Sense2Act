# -*- coding: utf-8 -*-
"""E3 同义改写稳定性(2026-10-22;《待跑实验清单》【B】)。

做法:tests/fixtures/predicate_stability.json 受控改写集(11 谓词正样本×
5 保义改写[3 避词+2 保词对照]+6 负样本)→ 对 ss_blocklist(data/config/
credibility_rules.json)纯子串匹配计算:
- 漏拦率:正样本语义仍是 beyond_single_doc(期望拦截),避词改写后
  blocklist 不再 firing 的比例=**查全损失的定量画像**(E2 动机证据);
- 误拦率:负样本(期望放行)中 blocklist firing 的比例=**查准损失**
  (自证复述含触发词的误拦形态,同 10-16 发现四的文本模式债);
- 判决路径影响:漏拦∧该 claim 拿到权威单源根 → 单源例外放行 → 过度断言
  风险(发现四机制),定性说明;
- 改写集沉淀:本 fixture 即手术包件 4 的预注册测试集(标注器实现后按
  expected_beyond 验票,test_predicate_stability.py 锁结构)。

诚实边界:改写集为受控构造,读数是 blocklist 能力画像的下界,非自然分布;
LLM 保义改写扩样挂账(等 .env key)。

用法:python tests/_e3_rewrite.py   (纯读,零 LLM)
"""
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "predicate_stability.json"
RULES = ROOT / "data" / "config" / "credibility_rules.json"
REPORT = pathlib.Path(r"D:/大创参考/实施方案/E3同义改写稳定性-20261022.md")


def main() -> int:
    fx = json.load(open(FIXTURE, encoding="utf-8"))
    blocklist = json.load(open(RULES, encoding="utf-8-sig"))[
        "single_source_exception_blocklist"]

    def firing(text: str) -> list[str]:
        return [p for p in blocklist if p in (text or "")]

    n_avoid = miss_avoid = n_keep = miss_keep = n_neg = false_fire = 0
    miss_rows, ff_rows = [], []
    for p in fx["positives"]:
        base_hit = firing(p["claim"])
        for r in p["rewrites"]:
            hits = firing(r["text"])
            if r["keep_word"]:
                n_keep += 1
                if not hits:
                    miss_keep += 1
                    miss_rows.append((p["id"], r["text"], "保词仍漏!"))
            else:
                n_avoid += 1
                if not hits:
                    miss_avoid += 1
                    miss_rows.append((p["id"], r["text"],
                                      f"原句触发={base_hit}"))
    for n in fx["negatives"]:
        n_neg += 1
        hits = firing(n["claim"])
        if hits:
            false_fire += 1
            ff_rows.append((n["id"], hits, n["note"][:40]))

    rate = lambda a, b: f"{a}/{b} = {a / b:.3f}" if b else "—"
    L = [
        "# E3 同义改写稳定性 · blocklist 触发面画像(2026-10-22)",
        "",
        "> 定位:隐性梯度收口的定量画像(方案 §十一);blocklist=纯子串匹配",
        f"> ({len(blocklist)} 词),改写集为受控构造(下界画像;LLM 扩样挂账等 key)。",
        f"> fixture=`tests/fixtures/predicate_stability.json`(同件 4 预注册测试集)。",
        "",
        "## 读数",
        "",
        f"- **漏拦率(避词改写,期望拦→实际放行)**:"
        f"{rate(miss_avoid, n_avoid)}——即'改个说法就绕开负清单'的定量证据;",
        f"- 保词改写对照 firing 存活:{rate(n_keep - miss_keep, n_keep)}"
        "(保词句式变化不应漏拦,漏=子串序敏感);",
        f"- **误拦率(负样本,期望放行→实际拦截)**:"
        f"{rate(false_fire, n_neg)}——自证复述含触发词即误拦(查准损失,",
        "  若该条走权威单源例外路径会被错误降级到双根慢路=晚证实);",
        "",
        "## E2 判据输入(硬闸门三判据之证据侧)",
        "",
        "- 判据 1(查全显著提升)的动机读数=上表漏拦率;",
        "- 判据 2(查准不塌)的基线=上表误拦率(标注器须 ≤ 此值);",
        "- 判据 3(同义改写稳定)=本 fixture 验票(标注器实现后跑);",
        "",
        "## 漏拦明细(避词改写后 blocklist 全不命中)",
        "",
        "| 正样本 | 改写 | 原句触发词 |", "|---|---|---|",
    ]
    L += [f"| {pid} | {text} | {why} |" for pid, text, why in miss_rows]
    if ff_rows:
        L += ["", "## 误拦明细(负样本被 blocklist 命中)", "",
              "| 负样本 | 命中词 | 说明 |", "|---|---|---|"]
        L += [f"| {nid} | {','.join(hits)} | {note} |"
              for nid, hits, note in ff_rows]
    L += ["", "## 判决路径影响(定性)", "",
          "- 漏拦:beyond_single_doc 断言若拿到权威单源根→单源例外放行→已证实",
          "  =**过度断言通道**(10-16 发现四同机制);",
          "- 误拦:自证复述条被拦→不走单源例外→落双根慢路=**过度保守**(晚证实,",
          "  宁窄勿宽的既定取舍,方向安全但拖慢);",
          "- 结论:blocklist 两头都有损耗且随措辞漂移——E2(谓词形态标注)的",
          "  动机定量成立,硬闸门实验(E2 live)等 key 后执行。"]
    REPORT.write_text("\r\n".join(L) + "\r\n", encoding="utf-8")
    print(f"[E3] 报告 → {REPORT}")
    print(f"[E3] 漏拦 {miss_avoid}/{n_avoid} | 保词存活 "
          f"{n_keep - miss_keep}/{n_keep} | 误拦 {false_fire}/{n_neg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
