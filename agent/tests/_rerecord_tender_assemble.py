"""统一重录波 Phase 0d:tender 5 案详情补抓 + v2 提单装配。

用法: PYTHONUTF8=1 python tests/_rerecord_tender_assemble.py
前置: tests/_rerecord_sweep.py 已跑(挑案依据=runs/assembled/_rerecord_ccgp_sweep.json)。
产出: eval/bench_staging/<case_id>/{_detail_fields.json,_detail_body.txt}
     + runs/assembled/_rerecord_tender5.json(v2 提单)→ assemble 落信封。
诚实纪律: 无企业画像映射→检测分数/历史字段全部省略(不伪造);
     project_summary 仅由公告字段+正文前段合成,来源全部白纸黑字。
"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from sense2act.crawler.egress import EgressHttpClient
from sense2act.crawler.adapters.ccgp import (
    _CHALLENGE_MARKERS, parse_detail_body, parse_detail_fields)

# 跨行业跨省挑选(避开已有重仓:医疗设备/林业/科研仪器);stage=招标采购。
# 注:榆林体育局案(27545527)因正文含"验证码"(注会报备用语)触发适配器
# challenge 标记误报,已换为纳雍太阳能路灯案——误报本身登记为波后修复项。
CHOSEN = {
    "tender_nayong_streetlamp": "https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202610/t20261022_27545307.htm",
    "tender_nantong_court": "https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202610/t20261022_27545286.htm",
    "tender_yichun_env": "https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202610/t20261022_27545356.htm",
    "tender_dalian_police": "https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202610/t20261022_27545292.htm",
    "tender_xinzhou_college": "https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202610/t20261022_27545297.htm",
}
SWEEP = Path("runs/assembled/_rerecord_ccgp_sweep.json")
BATCH_OUT = Path("runs/assembled/_rerecord_tender5.json")
STAGING = Path("eval/bench_staging")


def main() -> None:
    items = {it["url"]: it for it in
             json.loads(SWEEP.read_text(encoding="utf-8"))}
    http = EgressHttpClient(
        record_path="runs/assembled/_rerecord_tender5.egress.json")
    slips = []
    for case_id, url in CHOSEN.items():
        item = items[url]
        resp = http.get(url)
        assert resp.status_code == 200, (case_id, resp.status_code)
        assert not any(m in resp.text for m in ("verify", "验证码")), case_id
        fields = parse_detail_fields(resp.text)
        body = parse_detail_body(resp.text) or ""
        # 拦截页标记体检:标记出现在正文内=误报(登记),出现在正文外=真拦截。
        # 与适配器 _enrich_with_detail 同词表;真拦截如实停,不对抗。
        body_hits = [m for m in _CHALLENGE_MARKERS if m in body]
        all_hits = [m for m in _CHALLENGE_MARKERS if m in resp.text]
        outside = [m for m in all_hits if m not in body_hits]
        if outside:
            print(f"[SKIP] {case_id} 正文外命中拦截标记 {outside}——真拦截,换案")
            continue
        if body_hits:
            print(f"[NOTE] {case_id} 正文含标记词 {body_hits}(适配器会将此页"
                  f"误判拦截→live 将降级标题级;本装配照常带字段,误报已登记)")
        case_dir = STAGING / case_id
        case_dir.mkdir(parents=True, exist_ok=True)
        (case_dir / "_detail_fields.json").write_text(
            json.dumps(fields, ensure_ascii=False, indent=1),
            encoding="utf-8")
        (case_dir / "_detail_body.txt").write_text(body, encoding="utf-8")
        summary = (f"{item['title']};采购单位:{item['buyer']}"
                   + (f";代理机构:{fields['agency']}" if fields["agency"] else "")
                   + (f";正文摘要:{body[:120]}" if body else ""))
        pno = fields["project_no"] or item.get("project_no") or ""
        payload = {
            "project_id": "R-" + hashlib.sha1(url.encode()).hexdigest()[:16],
            "title": item["title"],
            "buyer": item["buyer"],
            "publish_date": item["published_at"][:10],
            "project_summary": summary,
            "source_url": url,
            "signal_reason": (
                "统一重录波 Phase 0d 回灌:ccgp 公开招标真实公告,"
                "跨行业跨省挑选;无企业画像映射,检测分数如实缺省。"),
        }
        if fields["budget_yuan"] is not None:
            payload["amount_yuan"] = fields["budget_yuan"]
        if pno:
            payload["procurement_project_id"] = pno
        slip = {
            "signal_id": f"SIG-RERECORD-{item['dedup_key'].split(':')[1]}",
            "company_id": "C-RERECORD-TENDER",
            "kind": "tender",
            "payload": payload,
        }
        slips.append(slip)
        print(f"[OK] {case_id} 预算={fields['budget_yuan']} "
              f"编号={pno!r} 正文={len(body)}字 截止={fields['deadline']!r}")
    BATCH_OUT.write_text(json.dumps(slips, ensure_ascii=False, indent=1),
                         encoding="utf-8")
    print(f"v2 提单 {len(slips)} 条 -> {BATCH_OUT}")


if __name__ == "__main__":
    main()
