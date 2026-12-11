"""Execute an already started, exact document grant through the cloud browser."""
import os
import re
import time
import uuid
from urllib.parse import urlsplit, parse_qs


def document_execution_context(context,grant):
    document=grant.get('document',{})
    draft=context.get('approved_draft',{})
    if document.get('assessment')!=context.get('task_verification') or any(document.get(key)!=draft.get(key) for key in ('title','body','citations')):
        raise RuntimeError('Document execution gate context differs from the confirmed draft')
    # The exact grant already contains the whole assessment and all citations.
    # Do not repeat those snapshots two more times in a bounded model request.
    return {'authorized_action':grant,'task_plan':context.get('task_plan'),
        'original_decision':context.get('original_decision'),
        'draft_action':{k:v for k,v in draft.items() if k not in {'title','body','citations'}}}


def execute_document(api, task, grant, settings, session_id, inspect_only=False):
    from agentarts.sdk.tools import Browser
    from agentarts_execute_work_item import current_url, save_button_center
    from sense2act.bridge.agentarts import AgentArtsConfig, AgentArtsRuntime
    import json
    runtime=AgentArtsRuntime(AgentArtsConfig(settings['AGENTARTS_INVOCATION_URL'],settings['AGENTARTS_RUNTIME_API_KEY'],settings['AGENTARTS_RUNTIME_VERSION']))
    result=runtime.invoke(session_id='sense2act-doc-'+task['id']+'-'+uuid.uuid4().hex[:12],
        instruction='只检查本次给定的授权对象。authorized_action.action 为 create_business_document，且 authorized_action.document.body 非空、authorized_action.document.citations 非空时，仅返回 SAFE_DOCUMENT，否则返回 STOP。引用在独立的 citations 数组中。record_source 和 investigate_gap 均可保存为说明文档；核验为未知不阻止保存其解释，保存不表示原业务条件成立。不得改写正文，不执行工具，不采用历史会话中的其他任务。',
        context=document_execution_context(json.loads(task['context_json']),grant))
    if result['summary'].strip()!='SAFE_DOCUMENT':raise RuntimeError('Document execution gate did not pass; no browser action attempted')
    print('document_gate_passed=true',flush=True)
    existing=api.call('GET',f"/internal/agent-executions/{task['id']}/documents",internal=True)
    if len(existing)>1:raise RuntimeError('Multiple documents require review')
    if not existing:
        os.environ['AGENTARTS_BROWSER_DATA_ENDPOINT']=settings['AGENTARTS_BROWSER_DATA_ENDPOINT']
        browser=Browser(region=settings['AGENTARTS_REGION'],auth_type='API_KEY',verify_ssl=False)
        browser.browser_name=settings['AGENTARTS_BROWSER_NAME'];browser.session_id=session_id
        key=settings['HUAWEICLOUD_SDK_BROWSER_API_KEY']
        browser.release_control(api_key=key)
        target=settings['SENSE2ACT_PUBLIC_BASE_URL'].rstrip('/')+'/?execution='+task['id']+'&run='+result['execution_id']+'#/artifacts'
        browser.navigate(url=target,api_key=key)
        # Navigating to the same URL may retain the previous React task state.
        browser.refresh(api_key=key);browser.wait(5.0,api_key=key)
        actual,expected=urlsplit(current_url(browser,key)),urlsplit(target)
        if (actual.scheme,actual.netloc,actual.path,actual.fragment)!=(expected.scheme,expected.netloc,expected.path,expected.fragment) or parse_qs(actual.query).get('execution')!=[task['id']]:
            raise RuntimeError('Authorized document page not reached')
        if inspect_only:
            print('inspection_ready=true runtime_execution_id='+str(result['execution_id']),flush=True)
            return
        button=None
        for _ in range(10):
            button=save_button_center(browser,key,minimum_blue=25,minimum_rows=20,document_mode=True)
            if button is not None:break
            browser.wait(2.0,api_key=key)
        if button is None:raise RuntimeError('Authorized document save control not visible')
        print('document_save_button='+str(button),flush=True)
        browser.mouse_click(*button,api_key=key)
        for _ in range(10):
            existing=api.call('GET',f"/internal/agent-executions/{task['id']}/documents",internal=True)
            if existing:break
            time.sleep(1)
        if len(existing)!=1:raise RuntimeError('Document save result is uncertain')
    api.call('POST',f"/internal/agent-executions/{task['id']}/verify-document",{
        'document_id':existing[0]['id'],'runtime_execution_id':result['execution_id']},internal=True)
    print('document_verified='+existing[0]['id'],flush=True)
