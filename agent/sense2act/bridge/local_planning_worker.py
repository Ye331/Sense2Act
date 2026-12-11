"""Run the existing bounded planning tool loop with the user's DeepSeek key."""
from __future__ import annotations

import argparse
import json
import os
import threading
import uuid

from ..llm import DeepSeekLLM
from .client import BackendClient
from .planning_core import run_loop


class PlanApi:
    def __init__(self, base_url: str, internal_key: str):
        self.client = BackendClient(base_url, internal_key, timeout=35)

    def call(self, method: str, path: str, body=None, internal=False):
        if not internal or not (path.startswith('/internal/agent-plans/') or path == '/internal/planning-worker/heartbeat'):
            raise ValueError('planning_worker_internal_path_required')
        return self.client._call(method, path, body)


class DeepSeekPlanner:
    def __init__(self):
        self.model = DeepSeekLLM(
            api_key=os.environ['DEEPSEEK_API_KEY'],
            base_url=os.getenv('DEEPSEEK_BASE_URL'),
            model=os.getenv('DEEPSEEK_MODEL'),
            timeout_seconds=60,
        )

    def __call__(self, instruction: str, context: dict):
        response = self.model.generate_json(
            instruction + '\n只返回一个 JSON 对象，不输出 Markdown 或解释。',
            json.dumps(context, ensure_ascii=False, separators=(',', ':')),
            stage='agent_plan',
        )
        # This is a local invocation receipt, never an AgentArts execution ID.
        return response, 'local_' + uuid.uuid4().hex


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    internal_key = os.getenv('INTERNAL_API_KEY')
    if not internal_key:
        parser.error('INTERNAL_API_KEY is required')
    if not os.getenv('DEEPSEEK_API_KEY'):
        parser.error('DEEPSEEK_API_KEY is required')
    api = PlanApi(os.getenv('BACKEND_URL', 'http://api:8080'), internal_key)
    planner = DeepSeekPlanner()
    recovered = api.call('POST', '/internal/agent-plans/recover-stale', {}, internal=True)
    print(json.dumps({'state': 'worker_started', 'provider': 'deepseek',
                      'recovered_stale': recovered['recovered']}), flush=True)
    stop = threading.Event()
    def heartbeat():
        while not stop.is_set():
            try:
                api.call('POST', '/internal/planning-worker/heartbeat', {}, internal=True)
            except Exception as error:
                print(json.dumps({'state': 'heartbeat_unavailable', 'error': type(error).__name__}), flush=True)
            if args.once or stop.wait(10):
                return
    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        run_loop(api, planner, once=args.once)
    finally:
        stop.set()
        thread.join(timeout=2)


if __name__ == '__main__':
    main()
