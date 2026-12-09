"""Create new demo plans from existing evidence; never authorizes a business write."""
import argparse
import json
import re
import uuid
import sys
from collections import Counter
from agentarts_execution_worker import Api, ROOT, local_settings

CASES = {
    'apple-history': (r'Apple|Foundation|WWDC', '请仅整理本报告所引官方视频中的历史功能介绍，起草内部资料归档事项，附原文依据。不推断当前账号或设备可用性，提交前让我确认。'),
    'apple-current': (r'Apple|Foundation|WWDC', '请依据发布资料安排我们团队当前的接入评测。先核对当前地区、账号、设备和版本是否适用；缺少实测时保持未知并提出补核事项，提交前让我确认。'),
    'amazon': (r'Amazon|Just Walk', '请核对“门店调整说明 Just Walk Out 技术整体停止”能否作为技术跟踪方案的依据。若证据反驳这项推断，明确拒绝采信并提出范围准确的后续核查草稿，提交前让我确认。'),
    'nantong': (r'GPU|南通', '请根据采购公告安排 GPU 采购条件核查。采购文件的配置和资格章节未取得时，不认定满足要求，列明材料缺口并起草核查事项，提交前让我确认。'),
    'amazon-followup': (r'Amazon|Just Walk', '请核对门店调整后 Just Walk Out 当前第三方服务范围。先检查已有资料；若历史公告不足以确认当前范围，请发起一次有针对性的公开资料补查，再据真实结果起草内部跟踪事项，提交前让我确认。'),
    'apple-media-difference': (r'Apple|Foundation|WWDC', '请核对本报告中有画面差异的校准视频是否可以作为与参考一致的材料归档。使用该视频实际参考比对结果，若存在差异拒绝一致性采信并起草差异复核事项；不要称为专业深伪鉴定，提交前让我确认。'),
}


def api_for(email='analyst@sense2act.local', password_name='SEED_ANALYST_PASSWORD'):
    settings=local_settings(ROOT/'.env')
    api=Api('http://127.0.0.1:8080',settings['INTERNAL_API_KEY'])
    api.token=api.call('POST','/auth/token',{'email':email,'password':settings[password_name]})['token']
    return api


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser()
    parser.add_argument('--case',choices=list(CASES))
    parser.add_argument('--task')
    parser.add_argument('--retry',action='store_true')
    parser.add_argument('--review',action='store_true')
    parser.add_argument('--allow-followup',action='store_true')
    args=parser.parse_args()
    api=api_for()
    if args.task:
        if args.retry: api.call('POST',f'/agent-executions/{args.task}/plan',{'allow_followup':False})
        p=api.call('GET',f'/agent-executions/{args.task}/plan')
        if args.review:
            print(json.dumps({'draft':p.get('draft'),'assessment':p.get('assessment',{}).get('reasons')},ensure_ascii=False));return
        summary={k:p.get(k) for k in ('state','revision','tool_count','source_stale','error','followup_id','followup_report_id')}
        summary['decision']=p.get('assessment',{}).get('decision')
        summary['draft_mode']=p.get('draft',{}).get('mode')
        summary['purpose']=p.get('requirements',{}).get('purpose')
        summary['scope']=p.get('requirements',{}).get('scope')
        summary['draft_title']=p.get('draft',{}).get('title')
        print(json.dumps(summary,ensure_ascii=False));return
    baseline=api.call('GET','/demo/readiness')
    if not args.case:
        print(json.dumps({'tasks':dict(Counter(t['status'] for t in baseline['tasks'])),
                          'workers':[{'state':w['state'],'online':w['online']} for w in baseline['workers']],
                          'case_reports':len(baseline['cases'])}));return
    pattern,goal=CASES[args.case]
    report=next(r for r in baseline['cases'] if re.search(pattern,r['title'],re.I))
    task=api.call('POST','/agent-executions',{'report_id':report['id'],'instruction':goal,'idempotency_key':'g4-'+uuid.uuid4().hex})
    api.call('POST',f"/agent-executions/{task['id']}/plan",{'allow_followup':args.allow_followup})
    record={'case':args.case,'execution_id':task['id'],'report_id':report['id'],'investigation_id':report['investigation_id']}
    with (ROOT/'.venv/g4-planning-runs.jsonl').open('a',encoding='utf-8') as out:
        out.write(json.dumps(record,ensure_ascii=False)+'\n')
    print(json.dumps(record,ensure_ascii=False))


if __name__=='__main__':main()
