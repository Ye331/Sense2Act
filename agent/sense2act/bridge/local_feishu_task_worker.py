"""Create one explicitly authorized Feishu task and verify it by remote readback."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .client import BackendClient


class FeishuError(RuntimeError):
    def __init__(self, category: str):
        super().__init__(category)
        self.category = category


class FeishuClient:
    def __init__(self, app_id: str, app_secret: str, *, token_url: str = 'https://accounts.feishu.cn/oauth/v3/token',
                 api_base: str = 'https://open.feishu.cn/open-apis', timeout: float = 25):
        self.app_id, self.app_secret = app_id, app_secret
        self.token_url, self.api_base, self.timeout = token_url, api_base.rstrip('/'), timeout
        self._token, self._expires_at = '', 0.0

    def _request(self, method: str, url: str, *, body: dict | None = None, token: str = '') -> dict:
        raw = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
        headers = {'Accept': 'application/json'}
        if raw is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
        if token:
            headers['Authorization'] = 'Bearer ' + token
        req = urllib.request.Request(url, data=raw, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                status, content = response.status, response.read(1_000_000)
        except urllib.error.HTTPError as error:
            status, content = error.code, error.read(1_000_000)
        except (OSError, TimeoutError) as error:
            raise FeishuError('network_unavailable') from error
        try:
            result = json.loads(content.decode('utf-8'))
        except (UnicodeError, ValueError) as error:
            raise FeishuError('invalid_response') from error
        if status < 200 or status >= 300 or result.get('code', 0) != 0:
            # Never print the response body: platform errors can echo request text.
            raise FeishuError('api_http_' + str(status) if status != 200 else 'api_rejected')
        return result

    def token(self) -> str:
        if self._token and time.monotonic() < self._expires_at:
            return self._token
        result = self._request('POST', self.token_url, body={
            'grant_type': 'client_credentials', 'client_id': self.app_id,
            'client_secret': self.app_secret})
        token = result.get('access_token') or ''
        expires = result.get('expires_in')
        if not token or not isinstance(expires, int) or expires <= 0:
            raise FeishuError('token_response_invalid')
        self._token, self._expires_at = token, time.monotonic() + max(1, expires - 60)
        return token

    def create(self, grant: dict, client_token: str) -> str:
        body = {'summary': grant['summary'], 'description': grant['description'],
                'members': [{'id': grant['assignee_open_id'], 'type': 'user', 'role': 'assignee'}],
                'client_token': client_token}
        if grant['tasklist_guid']:
            body['tasklists'] = [{'tasklist_guid': grant['tasklist_guid']}]
        result = self._request('POST', self.api_base + '/task/v2/tasks?user_id_type=open_id',
                               body=body, token=self.token())
        guid = result.get('data', {}).get('task', {}).get('guid', '')
        if not re.fullmatch(r'[A-Za-z0-9-]{8,100}', guid):
            raise FeishuError('create_receipt_missing')
        return guid

    def readback(self, guid: str, tasklist_guid: str) -> dict:
        path = '/task/v2/tasks/' + urllib.parse.quote(guid, safe='')
        result = self._request('GET', self.api_base + path + '?user_id_type=open_id', token=self.token())
        task = result.get('data', {}).get('task', {})
        assignees = [member.get('id') for member in task.get('members', [])
                     if member.get('type') == 'user' and member.get('role') == 'assignee']
        if len(assignees) != 1:
            raise FeishuError('assignee_readback_ambiguous')
        if tasklist_guid:
            lists = self._request('GET', self.api_base + path + '/tasklists', token=self.token())
            listed = [entry.get('tasklist_guid') for entry in lists.get('data', {}).get('tasklists', [])]
            if tasklist_guid not in listed:
                raise FeishuError('tasklist_readback_mismatch')
        return {'task_guid': task.get('guid', ''), 'summary': task.get('summary', ''),
                'description': task.get('description', ''), 'assignee_open_id': assignees[0],
                'tasklist_guid': tasklist_guid}


def run_once(api: BackendClient, feishu: FeishuClient) -> bool:
    rows = api._call('GET', '/internal/feishu-task-exports/next')
    if not rows:
        return False
    row = rows[0]
    export_id = row['id']
    if row['status'] == 'queued':
        row = api._call('POST', f'/internal/feishu-task-exports/{export_id}/claim', {})
        grant, guid = row['authorization'], ''
        try:
            guid = feishu.create(grant, row['client_token'])
            api._call('POST', f'/internal/feishu-task-exports/{export_id}/receipt', {'task_guid': guid})
        except Exception as error:
            # A request may have reached Feishu even when its response was lost.
            # Never issue a second create call automatically.
            api._call('POST', f'/internal/feishu-task-exports/{export_id}/needs-review',
                      {'code': error.category if isinstance(error, FeishuError) else 'create_result_unknown'})
            print(json.dumps({'state': 'needs_review', 'export_id': export_id}), flush=True)
            return True
    else:
        grant = json.loads(row['authorization_json'])
        guid = row['task_guid']
    try:
        readback = feishu.readback(guid, grant['tasklist_guid'])
        result = api._call('POST', f'/internal/feishu-task-exports/{export_id}/verify', readback)
        if result.get('status') != 'verified':
            raise FeishuError('readback_not_verified')
        print(json.dumps({'state': 'verified', 'export_id': export_id, 'task_guid': guid}), flush=True)
    except Exception as error:
        api._call('POST', f'/internal/feishu-task-exports/{export_id}/needs-review',
                  {'code': error.category if isinstance(error, FeishuError) else 'readback_unavailable'})
        print(json.dumps({'state': 'needs_review', 'export_id': export_id}), flush=True)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    app_id, app_secret, internal = (os.getenv(k, '') for k in ('FEISHU_APP_ID', 'FEISHU_APP_SECRET', 'INTERNAL_API_KEY'))
    if not all((app_id, app_secret, internal)):
        parser.error('FEISHU_APP_ID, FEISHU_APP_SECRET and INTERNAL_API_KEY are required')
    api = BackendClient(os.getenv('BACKEND_URL', 'http://api:8080'), internal, timeout=35)
    feishu = FeishuClient(app_id, app_secret,
                          token_url=os.getenv('FEISHU_TOKEN_URL', 'https://accounts.feishu.cn/oauth/v3/token'),
                          api_base=os.getenv('FEISHU_API_BASE_URL', 'https://open.feishu.cn/open-apis'))
    feishu.token()  # Do not take a queued write when app authentication is unavailable.
    stop = threading.Event()
    def heartbeat() -> None:
        while not stop.is_set():
            try:
                feishu.token()  # Only advertise a connection after credentials work.
                api._call('POST', '/internal/feishu-task-worker/heartbeat', {})
            except Exception as error:
                print(json.dumps({'state': 'connection_unavailable', 'category':
                                  error.category if isinstance(error, FeishuError) else type(error).__name__}), flush=True)
            if args.once or stop.wait(15):
                return
    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        while True:
            worked = run_once(api, feishu)
            if args.once:
                return
            if not worked:
                time.sleep(5)
    finally:
        stop.set()
        thread.join(timeout=2)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'state': 'worker_stopped', 'category': type(error).__name__}), file=sys.stderr)
        raise SystemExit(1)
