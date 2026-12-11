"""Structured planning through the deployed runtime; local host executes tools.

This is the documented host-orchestrated path, not native MCP tool calling.
"""
import json
import sys
import uuid
from pathlib import Path
from agentarts_browser_smoke import load_settings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'agent'))
from sense2act.bridge.agentarts import AgentArtsConfig, AgentArtsRuntime


def parse_object(text):
    text = text.strip()
    if text.startswith('```json\n') and text.endswith('```'):
        text = text[8:-3].strip()
    elif text.startswith('```\n') and text.endswith('```'):
        text = text[4:-3].strip()
    result = json.loads(text)
    if not isinstance(result, dict):
        raise ValueError('Expected one JSON object')
    return result


def invoke_json(instruction, context, session=None):
    settings = load_settings(ROOT / '.env.agentarts')
    runtime = AgentArtsRuntime(AgentArtsConfig(settings['AGENTARTS_INVOCATION_URL'],
        settings['AGENTARTS_RUNTIME_API_KEY'], settings['AGENTARTS_RUNTIME_VERSION']))
    response = runtime.invoke(session_id=session or 's2a-plan-'+uuid.uuid4().hex,
        instruction=instruction+'\n只返回一个 JSON 对象，不输出 Markdown 或解释。', context=context)
    try:
        parsed = parse_object(response['summary'])
    except (ValueError, TypeError):
        (ROOT/'.venv/planning-invalid-output.json').write_text(json.dumps({
            'execution_id':response['execution_id'],'output':response['summary']},ensure_ascii=False,indent=2),encoding='utf-8')
        raise
    return parsed, response['execution_id']
