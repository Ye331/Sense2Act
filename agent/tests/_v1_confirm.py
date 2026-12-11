# -*- coding: utf-8 -*-
"""V1 结构半强度金标确认:draft.json → bench golden.json 加法式并入。

背景(2026-10-20 拍板"V1 标注拆两半"):bench 9 件 166 条金标拆
- 结构半 151 条(现在标:corpus 已证实→中(自证) / 矛盾→冲突不评分;
  判据只依赖 claim 形态,跨 AV 永不返工)→ 本脚本负责并入;
- 供给半 15 条(world 断言,期望档依赖供给侧)→ 押后统一重录波终审,
  本脚本不碰。

用法:
    python tests/_v1_confirm.py           # 执行并入(幂等,可重跑)
    python tests/_v1_confirm.py --check   # 只校验不写

纪律:
- 加法式:只添 strength 字段,不改动任何现有字段(照 claim_kind 并入先例,
  评测器忽略未知字段);
- 数值零硬编码:anchor/score 全部从 draft.json 搬运,本脚本无任何档位常量
  (疫苗:数值参数必须从数据文件消费,代码不兜底);
- golden 已有 strength 且与 draft 不一致 → 报错退出,防覆盖人工改判;
- 写回保持原文件字节风格(indent=1 / CRLF / 无尾换行),git diff 只见新增行。
"""
import json
import pathlib
import sys
import datetime

sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parent.parent
DRAFT = pathlib.Path(r"D:/大创参考/金标与评测/V1强度金标-结构半-draft.json")
BENCH = ROOT / "eval" / "bench"


_GOLDEN_CACHE = {}  # case_id -> (golden 对象, claims 列表);同 case 只读一次,
                    # 多条 claim 改同一对象——否则后读的磁盘版会覆盖前面的改动


def load_golden(case_id):
    if case_id not in _GOLDEN_CACHE:
        g = json.load(open(BENCH / case_id / "golden.json", encoding="utf-8"))
        claims = g.get("claims") or g.get("items")
        if claims is None:
            raise SystemExit(f"[确认] {case_id}: golden.json 无 claims/items 键")
        _GOLDEN_CACHE[case_id] = (g, claims)
    return _GOLDEN_CACHE[case_id]


def serialize(obj):
    text = json.dumps(obj, ensure_ascii=False, indent=1)
    return text.replace("\n", "\r\n").encode("utf-8")


def main(check_only=False):
    draft = json.load(open(DRAFT, encoding="utf-8"))["claims"]
    items = [i for i in draft if i.get("v1_class") == "structural"]
    confirmed_at = datetime.date.today().isoformat()

    merged = skipped = errors = 0
    dirty = {}  # case_id -> golden 对象(有改动才写回)
    for it in items:
        case_id, draft_id = it["case_id"], it["draft_id"]
        g, claims = load_golden(case_id)
        hits = [c for c in claims if c.get("draft_id") == draft_id]
        if len(hits) != 1:
            print(f"[确认][错误] {case_id}/{draft_id}: 匹配 {len(hits)} 条(须恰 1)")
            errors += 1
            continue
        c = hits[0]
        if c.get("golden_status") != it["golden_status"]:
            print(f"[确认][错误] {case_id}/{draft_id}: status 不一致 "
                  f"(golden={c.get('golden_status')} draft={it['golden_status']})——draft 陈旧?")
            errors += 1
            continue
        strength = {
            "v1_class": "structural",
            "anchor": it["anchor_name"],
            "score": it["anchor_value"],  # 冲突条为 None=不评分,分类一致项单列
            "confirmed_at": confirmed_at,
        }
        if "strength" in c:
            if c["strength"] == strength:
                skipped += 1
                continue
            print(f"[确认][错误] {case_id}/{draft_id}: golden 已有不同 strength,拒绝覆盖 "
                  f"(现={c['strength']} 拟={strength})")
            errors += 1
            continue
        if check_only:
            merged += 1
            continue
        c["strength"] = strength
        dirty[case_id] = g
        merged += 1

    if check_only:
        print(f"[确认][--check] 结构半 {len(items)} 条:可并入 {merged} / 幂等跳过 {skipped} / 错误 {errors}")
        return 1 if errors else 0

    if errors:
        print(f"[确认] 存在 {errors} 个错误,未写任何文件(先修再跑)")
        return 1

    for case_id, g in dirty.items():
        path = BENCH / case_id / "golden.json"
        path.write_bytes(serialize(g))
        print(f"[确认] 写回 {path.relative_to(ROOT)}")

    print(f"[确认] 结构半 {len(items)} 条:并入 {merged} / 幂等跳过 {skipped} / 错误 {errors}"
          f" | confirmed_at={confirmed_at}(供给半 {sum(1 for i in draft if i.get('v1_class')=='supply')}"
          f" 条未动,押后重录波终审)")
    return 0


if __name__ == "__main__":
    sys.exit(main(check_only="--check" in sys.argv))
