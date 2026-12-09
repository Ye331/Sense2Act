"""G0: real model request -> real read-only API -> model observes fresh result."""
import json
import uuid
from agentarts_execution_worker import Api, ROOT, local_settings
from agentarts_plan_runtime import invoke_json


def validate_call(value):
    if set(value) != {'tool', 'arguments'} or value['tool'] != 'get_evidence' or value['arguments'] != {}:
        raise ValueError('Unapproved tool or parameters')


def main():
    c = local_settings(ROOT / '.env')
    api = Api('http://127.0.0.1:8080', c['INTERNAL_API_KEY'])
    api.token = api.call('POST', '/auth/token', {'email':'analyst@sense2act.local','password':c['SEED_ANALYST_PASSWORD']})['token']
    first, execution1 = invoke_json('本轮为只读工具能力验证。下一步选择 get_evidence 工具读取绑定报告的证据。工具无参数。输出 {"tool":"get_evidence","arguments":{}}，不要假装已经读取。',
        {'goal':'读取调查来源后决定下一项核验','available_tools':[{'name':'get_evidence','arguments':{}}]})
    validate_call(first)
    rows = api.call('GET', '/reports/rep_01M9B6TJA6V66HDJEZ5C6S31Q7/trust-evidences')
    nonce = uuid.uuid4().hex
    observed = {'tool':'get_evidence','receipt':nonce,'evidence_count':len(rows),
                'evidences':[{'id':r['id'],'excerpt':r['excerpt'][:350]} for r in rows[:3]]}
    second, execution2 = invoke_json('工具已实际执行，下面是回执。请返回 observed_receipt、evidence_count、next_tool 三项；next_tool 必须是 request_verification。准确回传回执编号和总数量，不得声称事实已经核实。', observed)
    assert second.get('observed_receipt') == nonce and second.get('evidence_count') == len(rows)
    assert second.get('next_tool') == 'request_verification'
    try: validate_call({'tool':'get_evidence','arguments':{'user_id':'foreign'}})
    except ValueError: pass
    else: raise AssertionError('Unexpected parameter accepted')
    result = {'mode':'host_orchestrated','real_api_read':True,'evidence_count':len(rows),
              'receipt_observed':True,'invalid_parameters_rejected':True,'execution_ids':[execution1,execution2]}
    (ROOT/'.venv/g0-planning-runtime.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))

if __name__ == '__main__': main()
