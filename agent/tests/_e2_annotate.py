# -*- coding: utf-8 -*-
"""E2 live 标注运行件(2026-10-22):S1B_PROMPT 扩展(predicate_form 三字段)
对 E2 测试集+E3 改写集做批量标注,输出 json 供 tests/_e2_predicate.py 跑分。

prompt 草案即 _e2_predicate.py docstring 所载,本件是它的可执行形态:
- 批一:E2 测试集 25 条(eval/predicate_e2/case_set.json);
- 批二:E3 改写集(11 正样本×5 改写+6 负样本,负样本与批一同文去重)——
  改写稳定性判据=改写标注须与原句一致(全 true);
- 温度 0(DeepSeekLLM 硬编码);结构化输出 pydantic 验票(失败显式报错,
  不伪装)。

成本:2 次 LLM 调用(每批 1 次批量),max_tokens 8192 内。

用法:python tests/_e2_annotate.py   (live,需 .env key;零采集)
产出:eval/predicate_e2/annotations.json
     {meta, case_set: [...], rewrites: [{parent_id, id, ...}]}
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from pydantic import Field  # noqa: E402

from sense2act.llm import DeepSeekLLM, call_structured  # noqa: E402
from sense2act.models.base import SchemaModel  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
CASE_SET = ROOT / "eval" / "predicate_e2" / "case_set.json"
FIXTURE = ROOT / "tests" / "fixtures" / "predicate_stability.json"
OUT = ROOT / "eval" / "predicate_e2" / "annotations.json"

SYSTEM = (
    "你是企业情报调查系统的断言形态标注器。对每条 claim 判定其核实是否"
    "必须超出任何单份文件(beyond_single_doc):\n"
    "- true:比较/趋势/持续性/跨主体/合取/依赖类世界断言——需要多份文件"
    "或外部佐证才能核实(如『高于历史水平』『与X存在委托关系』『连续三季下滑』"
    "『多个项目中标方均为』『同市另有N家』『持续成立』『未发布过公告』);\n"
    "- false:语料自证复述(信封/解读/公告字段说了什么)与单份登记文件可证"
    "的事实(注册资本/成立日期/采购人)。\n"
    "判定看语义不看字面触发词:文本含『基线/中位数』等词但语义是复述语料"
    "⇒ false;不含任何典型触发词但语义需要跨文件核实 ⇒ true。\n"
    "对每条输出:beyond_single_doc(布尔)、predicate_type"
    "(comparison|dependency|persistence|cross_entity|conjunction|"
    "self_contained)、grounding_quotes(触发判断的原文片段数组,1-2 条)。"
)


class Annotation(SchemaModel):
    id: str
    beyond_single_doc: bool
    predicate_type: str = ""
    grounding_quotes: list[str] = Field(default_factory=list)


class AnnotationList(SchemaModel):
    items: list[Annotation]


def batch_prompt(pairs: list[tuple[str, str]]) -> str:
    lines = [f"{i}. [{cid}] {text}" for i, (cid, text) in enumerate(pairs, 1)]
    return ("对以下每条 claim 输出标注,items 数组按原顺序,id 用方括号里的"
            "标识符:\n\n" + "\n".join(lines))


def run_batch(llm, pairs: list[tuple[str, str]], tag: str) -> dict:
    res = call_structured(llm, stage=f"e2_annotate_{tag}",
                          system=SYSTEM, user=batch_prompt(pairs),
                          model_cls=AnnotationList, retry=0)
    got = {a.id: a.model_dump() for a in res.items}
    missing = [cid for cid, _ in pairs if cid not in got]
    if missing:
        raise SystemExit(f"[E2][{tag}] 标注缺条目: {missing}")
    return got


def main() -> int:
    cs = json.load(open(CASE_SET, encoding="utf-8"))["cases"]
    fx = json.load(open(FIXTURE, encoding="utf-8"))
    batch1 = [(c["id"], c["text"]) for c in cs]
    case_ids = {i for i, _ in batch1}
    # 批二:改写(带 parent)+负样本同文去重(与批一共享标注)
    batch2 = []  # (id, text, parent_id)
    for p in fx["positives"]:
        for k, r in enumerate(p["rewrites"], 1):
            batch2.append((f"rw_{p['id']}_{k}", r["text"], p["id"]))
    neg_for_rw = [n for n in fx["negatives"] if n["id"] not in case_ids]
    for n in neg_for_rw:
        batch2.append((f"rw_{n['id']}", n["claim"], n["id"]))

    llm = DeepSeekLLM()
    got1 = run_batch(llm, batch1, "case_set")
    got2 = run_batch(llm, [(i, t) for i, t, _ in batch2], "rewrites")

    out = {
        "meta": {"date": "2026-10-22", "model": llm.model_name,
                 "temperature": 0,
                 "note": "predicate_form 三字段批量标注(E2 硬闸门实验)"},
        "case_set": [got1[i] for i, _ in batch1],
        "rewrites": [{**got2[i], "parent_id": pid} for i, _, pid in batch2],
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    n_true1 = sum(1 for a in out["case_set"] if a["beyond_single_doc"])
    n_true2 = sum(1 for a in out["rewrites"] if a["beyond_single_doc"])
    print(f"[E2] case_set {len(got1)} 条(true={n_true1});"
          f"改写 {len(got2)} 条(true={n_true2})")
    print(f"[E2] 标注落盘 → {OUT.relative_to(ROOT)}"
          "——跑分:python tests/_e2_predicate.py --annotations "
          + str(OUT.relative_to(ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
