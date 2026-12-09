"""Check real automatic baseline, conservative semantics, context and recovery guard."""
import json
import time
import uuid
from agentarts_execution_worker import Api,ROOT,local_settings

def main():
    config=local_settings(ROOT/'.env'); api=Api('http://127.0.0.1:8080',config['INTERNAL_API_KEY'])
    api.token=api.call('POST','/auth/token',{'email':'analyst@sense2act.local','password':config['SEED_ANALYST_PASSWORD']})['token']
    report='rep_01M9B6TJA6V66HDJEZ5C6S31Q7'
    claims=api.call('GET',f'/reports/{report}/trust-claims')
    auto=[r for r in claims if r['origin']=='automatic_review']
    assert auto,'No automatic report review registered'
    checks=api.call('GET',f'/reports/{report}/trust-checks')
    for claim in auto:
        rows=[r for r in checks if r['claim_id']==claim['id']]
        assert len(rows)==5
        assert all(r['status'] in ('not_checked','inconclusive') for r in rows)
        assert all(not r['specialist_validated'] for r in rows)
        result=api.call('POST',f'/reports/{report}/trust-assessment',{'intended_use':claim['intended_use'],'action_type':claim['action_type'],'scope':json.loads(claim['scope_json'])})
        assert result['decision']=='unknown'
    before={row['id'] for row in checks}
    time.sleep(16)
    assert before=={row['id'] for row in api.call('GET',f'/reports/{report}/trust-checks')}
    print('automatic_five_dimensions_unknown_idempotent=true')
    for suffix,expected in [('historical','eligible'),('wrong_reasoning','condition_not_met'),('current_availability','unknown')]:
        claim=next(c for c in claims if c['id'].endswith('_'+suffix))
        result=api.call('POST',f'/reports/{report}/trust-assessment',{'intended_use':claim['intended_use'],'action_type':claim['action_type'],'scope':json.loads(claim['scope_json'])})
        assert result['decision']==expected
        print('old_case_regression_'+suffix+'='+expected)
    task=api.call('POST','/agent-executions',{'report_id':report,'instruction':'查看视频对比记录并保留来源限制；本次仅验证上下文，不授权操作。','idempotency_key':str(uuid.uuid4())})
    try:
        context=json.loads(task['context_json'])
        assert context['task_trust_assessments']
        reviews=context['media_reference_reviews']
        assert reviews and any('five_dimensions' in row['result'] for row in reviews)
        assert all(row['result']['deepfake_detection']=='not_checked' for row in reviews)
        assert all('previews' not in row['result'] for row in reviews)
        try: api.call('POST',f"/agent-executions/{task['id']}/recover-interrupted",{})
        except RuntimeError: pass
        else: raise AssertionError('Non-running task incorrectly recovered')
        print('agent_context_media_dimensions_and_recovery_guard=true')
    finally: api.call('POST',f"/agent-executions/{task['id']}/cancel",{})
    readiness=api.call('GET','/demo/readiness')
    assert readiness['media_workers'][0]['online']
    print('media_worker_heartbeat_online=true')
if __name__=='__main__':main()
