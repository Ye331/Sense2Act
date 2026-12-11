"""Save only approved internal documents, then verify via a separate API readback."""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import uuid

from .client import BackendClient


def run_once(api: BackendClient) -> bool:
    recoverable = api._call('GET', '/internal/business-documents/recoverable')
    if recoverable:
        task_id, document_id = recoverable[0]['id'], recoverable[0]['document_id']
        if not document_id:
            saved = api._call('POST', f'/internal/agent-executions/{task_id}/save-local-document', {})
            document_id = saved['id']
    else:
        queued = api._call('GET', '/internal/business-documents/queued')
        if not queued:
            return False
        task_id = queued[0]['id']
        api._call('POST', f'/internal/agent-executions/{task_id}/start-local-document', {})
        saved = api._call('POST', f'/internal/agent-executions/{task_id}/save-local-document', {})
        document_id = saved['id']
    # A distinct HTTP request reads the committed row and checks it against the grant.
    found = api._call('GET', f'/internal/agent-executions/{task_id}/documents')
    if len(found) != 1 or found[0]['id'] != document_id:
        raise RuntimeError('document_readback_mismatch')
    verified = api._call('POST', f'/internal/agent-executions/{task_id}/verify-document',
                         {'document_id': document_id,
                          'runtime_execution_id': 'localdoc_' + uuid.uuid4().hex})
    if verified.get('status') != 'succeeded':
        raise RuntimeError('document_not_verified')
    print(json.dumps({'state': 'document_verified', 'task_id': task_id,
                      'document_id': document_id}), flush=True)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    key = os.getenv('INTERNAL_API_KEY')
    if not key:
        parser.error('INTERNAL_API_KEY is required')
    api = BackendClient(os.getenv('BACKEND_URL', 'http://api:8080'), key, timeout=35)
    stop = threading.Event()
    def heartbeat():
        while not stop.is_set():
            try:
                api._call('POST', '/internal/document-worker/heartbeat', {})
            except Exception as error:
                print(json.dumps({'state': 'heartbeat_unavailable', 'error': type(error).__name__}), flush=True)
            if args.once or stop.wait(10):
                return
    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    print(json.dumps({'state': 'worker_started', 'executor': 'local_document'}), flush=True)
    try:
        while True:
            worked = run_once(api)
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
        print(json.dumps({'state': 'worker_stopped', 'error': type(error).__name__}), file=sys.stderr)
        raise SystemExit(1)
