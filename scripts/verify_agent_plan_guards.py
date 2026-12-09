"""Reject invalid confirmation attempts on existing demo drafts; never approve."""
import json
import re
import sys
from verify_agent_plan_flow import api_for,ROOT

def rejected(callback,label):
    try:callback()
    except RuntimeError as error:
        if not re.search(r'\[(?:400|403|404|409)\d*\]',str(error)):
            raise
        print(label+'=true')
    else:raise AssertionError(label+' was accepted')

def main():
    owner=api_for();other=api_for('admin@sense2act.local','SEED_ADMIN_PASSWORD')
    task=sys.argv[1]
    manifest=[json.loads(line) for line in (ROOT/'.venv/g4-planning-runs.jsonl').read_text().splitlines()]
    assert any(r['execution_id']==task for r in manifest)
    path=f'/agent-executions/{task}'
    plan=owner.call('GET',path+'/plan')
    assert plan['state']=='draft_ready'
    request={'revision':plan['revision'],'assessment_version':plan['assessment']['assessment_version'],'accept_alternative':True}
    rejected(lambda:other.call('GET',path+'/plan'),'other_owner_cannot_read_plan')
    rejected(lambda:owner.call('POST',path+'/approve-plan',{**request,'revision':plan['revision']-1}),'old_revision_rejected')
    rejected(lambda:owner.call('POST',path+'/approve-plan',{**request,'assessment_version':'invalid-version'}),'foreign_assessment_rejected')
    rejected(lambda:owner.call('POST',path+'/approve-plan',{**request,'accept_alternative':False}),'alternative_requires_confirmation')
    draft=plan['draft']
    grant={key:draft[key] for key in ('title','body','completion_criteria','assignee_id')};grant['evidence_ids']=[]
    rejected(lambda:owner.call('POST',path+'/authorize-work-item',grant),'legacy_grant_cannot_bypass_plan')
    assert owner.call('GET',path)['status']=='waiting_user'
    assert owner.call('GET',path+'/artifacts')==[]
    print('invalid_requests_created_no_artifacts=true')

if __name__=='__main__':main()
