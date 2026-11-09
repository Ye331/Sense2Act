# -*- coding: utf-8 -*-
"""V1 供给半强度金标确认:v1_supply_draft.json → bench golden.json 加法式并入。

背景(2026-10-25 重录波终审落地):供给半 15 条(world 断言期望档,跨 10 案,
2026-10-24 挂金标核对链顺手标)——用户人工抽查改判通过后,锚点值按
ess_rules.json(ess-0.2)查表填入 draft,本脚本并入 bench golden。
与 _v1_confirm(结构半)同款纪律:
- 加法式:只添 strength 字段,不改任何现有字段(评测器忽略未知字段);
- 数值零硬编码:anchor/score 全部从 draft 搬运,本脚本无档位常量;
- golden 已有不同 strength → 报错退出,防覆盖;
- status 兼容闸:锚点三态与 golden_status 终值不一致 = draft 陈旧,拒绝并入;
- 写回 CRLF/indent=1 保字节风格,git diff 只见新增行。

用法:
    python tests/_v1_confirm_supply.py           # 执行并入(幂等,可重跑)
    python tests/_v1_confirm_supply.py --check   # 只校验不写
"""
import datetime
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(__file__).resolve().parent.parent
DRAFT = ROOT / "eval" / "bench_staging" / "v1_supply_draft.json"
BENCH = ROOT / "eval" / "bench"

# 锚点三态相容表(判据层口径,来自 ess_rules.json anchors[].when 的三态前缀;
# 冲突=不评分,期望 golden_status=矛盾)
STATUS_OF_ANCHOR = {"强(双根权威)": "已证实", "强(权威单源)": "已证实",
                    "中(双根普通)": "已证实", "中(自证)": "已证实",
                    "候审": "待证实", "弱(孤证)": "待证实",
                    "弱(查过没有)": "待证实", "冲突": "矛盾"}

_GOLDEN_CACHE = {}


def load_golden(case_id):
    if case_id not in _GOLDEN_CACHE:
        g = json.load(open(BENCH / case_id / "golden.json", encoding="utf-8"))
        claims = g.get("claims") or g.get("items")
        if claims is None:
            raise SystemExit(f"[供给确认] {case_id}: golden.json 无 claims/items 键")
        _GOLDEN_CACHE[case_id] = (g, claims)
    return _GOLDEN_CACHE[case_id]


def serialize(obj):
    text = json.dumps(obj, ensure_ascii=False, indent=1)
    return text.replace("\n", "\r\n").encode("utf-8")


def main(check_only=False):
    items = json.load(open(DRAFT, encoding="utf-8"))["items"]
    confirmed_at = datetime.date.today().isoformat()
    merged = skipped = errors = 0
    dirty = {}
    for it in items:
        case_id, draft_id = it["case_id"], it["draft_id"]
        g, claims = load_golden(case_id)
        hits = [c for c in claims if c.get("draft_id") == draft_id]
        if len(hits) != 1:
            print(f"[供给确认][错误] {case_id}/{draft_id}: 匹配 {len(hits)} 条(须恰 1)")
            errors += 1
            continue
        c = hits[0]
        exp = STATUS_OF_ANCHOR.get(it["anchor_name"])
        if c.get("golden_status") != exp:
            print(f"[供给确认][错误] {case_id}/{draft_id}: status 不兼容 "
                  f"(golden={c.get('golden_status')} 锚 {it['anchor_name']} 期望 {exp})")
            errors += 1
            continue
        strength = {"v1_class": "supply",
                    "anchor": it["anchor_name"],
                    "score": it["anchor_value"],  # 冲突条为 None=不评分
                    "confirmed_at": confirmed_at}
        if "strength" in c:
            if c["strength"] == strength:
                skipped += 1
                continue
            print(f"[供给确认][错误] {case_id}/{draft_id}: golden 已有不同 strength,拒绝覆盖")
            errors += 1
            continue
        if check_only:
            merged += 1
            continue
        c["strength"] = strength
        dirty[case_id] = g
        merged += 1

    if check_only:
        print(f"[供给确认][--check] 供给半 {len(items)} 条:可并入 {merged} / "
              f"幂等跳过 {skipped} / 错误 {errors}")
        return 1 if errors else 0
    if errors:
        print(f"[供给确认] 存在 {errors} 个错误,未写任何文件(先修再跑)")
        return 1
    for case_id, g in dirty.items():
        (BENCH / case_id / "golden.json").write_bytes(serialize(g))
        print(f"[供给确认] {case_id}: 写回")
    print(f"[供给确认] 供给半 {len(items)} 条:并入 {merged} / 幂等跳过 {skipped} / "
          f"错误 {errors} | confirmed_at={confirmed_at}")
    return 0


if __name__ == "__main__":
    sys.exit(main(check_only="--check" in sys.argv))
