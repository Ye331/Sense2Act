"""Exercise recovery using a newly created, explicitly synthetic admin test task."""
import json
import re
import subprocess
import uuid
from agentarts_execution_worker import Api,ROOT,local_settings

def main():
    settings=local_settings(ROOT/'.env')
    admin=Api('http://127.0.0.1:8080',settings['INTERNAL_API_KEY'])
    admin.token=admin.call('POST','/auth/token',{'email':'admin@sense2act.local','password':settings['SEED_ADMIN_PASSWORD']})['token']
    analyst=Api('http://127.0.0.1:8080',settings['INTERNAL_API_KEY'])
    analyst.token=analyst.call('POST','/auth/token',{'email':'analyst@sense2act.local','password':settings['SEED_ANALYST_PASSWORD']})['token']
    task=admin.call('POST','/agent-executions',{'report_id':'rep_01M9B6TJA6V66HDJEZ5C6S31Q7','instruction':'中断恢复边界测试：不授权、不调用云浏览器，仅验证测试状态恢复。','idempotency_key':str(uuid.uuid4())})
    identifier=task['id'];assert re.fullmatch(r'exe_[A-Z0-9]{26}',identifier)
    def expect_rejected(api):
        try:api.call('POST',f'/agent-executions/{identifier}/recover-interrupted',{})
        except RuntimeError:return
        raise AssertionError('Unsafe recovery was accepted')
    expect_rejected(admin)
    sql=f"UPDATE agent_executions SET status='running',updated_at=now()-interval '11 minutes' WHERE id='{identifier}' AND status='waiting_user';"
    run=subprocess.run(['docker','compose','exec','-T','postgres','sh','-lc','psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1'],input=sql,text=True,capture_output=True)
    assert run.returncode==0
    expect_rejected(analyst)
    result=admin.call('POST',f'/agent-executions/{identifier}/recover-interrupted',{})
    assert result['status']=='waiting_user'
    expect_rejected(admin)
    assert admin.call('GET',f'/agent-executions/{identifier}/artifacts')==[]
    admin.call('POST',f'/agent-executions/{identifier}/cancel',{})
    print('interrupted_recovery_owner_guard_and_no_replay=true')
    print('synthetic_cancelled_task='+identifier)
if __name__=='__main__':main()
