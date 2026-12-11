"""Serial dispatcher for one owner's explicitly authorized cloud-browser tasks.

This demo worker reuses an already authenticated session. It never authorizes
tasks, logs in, or retries uncertain browser operations. Any execution failure
stops the worker so a recording operator can reconcile the business record.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
import threading

from demo import Api

ROOT = Path(__file__).resolve().parents[1]
ID = re.compile(r"exe_[A-Za-z0-9]{20,30}")


class WorkerHeartbeat:
    def __init__(self, api, owner):
        self.api, self.owner, self.state = api, owner, 'idle'
        self.stop = threading.Event()
    def send(self):
        try:
            self.api.call('POST','/internal/execution-workers/heartbeat',
                          {'owner_id':self.owner,'state':self.state},internal=True)
        except Exception:
            print('worker_heartbeat_unavailable=true',flush=True)
    def loop(self):
        while not self.stop.wait(10): self.send()
    def __enter__(self):
        self.send(); self.thread=threading.Thread(target=self.loop,daemon=True); self.thread.start(); return self
    def execute(self, callback, task):
        self.state='executing'; self.send()
        success=callback(task)
        self.state='idle' if success else 'needs_review'; self.send()
        return success
    def __exit__(self,*_):
        self.stop.set()
        if self.state != 'needs_review': self.state='stopped'
        self.send()


def local_settings(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    settings = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^\s*([^#=\s]+)\s*=\s*(.*)$", line)
        if match:
            value = match[2].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            settings[match[1]] = value
    return settings


@contextmanager
def session_lock(session_id: str, directory: Path):
    """OS lock: released on exit/crash, shared across owners for this session."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / f"agentarts-worker-{session_id}.lock").open("a+b") as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("This cloud session already has a local execution worker") from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def next_task(api: Api, owner: str) -> str | None:
    # Owner filtering happens before LIMIT on the server; another user's queue
    # cannot starve this session. Validate the response again before dispatch.
    rows = api.call("GET", f"/internal/agent-executions?limit=1&requested_by={owner}", internal=True)
    if not isinstance(rows, list) or len(rows) > 1:
        raise RuntimeError("Unexpected queue response")
    if not rows:
        return None
    row = rows[0]
    if row.get("requested_by") != owner or not ID.fullmatch(str(row.get("id", ""))):
        raise RuntimeError("Queue ownership or task identifier mismatch")
    return row["id"]


def defer_uncertain(api: Api, task: str) -> None:
    try:
        api.call("POST", f"/internal/agent-executions/{task}/defer", {
            "reason": "后台执行中断或超时；结果未知，请先检查关联事项，再决定是否重新授权"
        }, internal=True)
        print("task_needs_review=" + task, flush=True)
    except Exception:
        # A completed task cannot be downgraded. A disconnected API requires
        # reconciliation, never a claim of success or an automatic retry.
        print("task_reconciliation_required=" + task, flush=True)


def run_one(api: Api, task: str, session: str, timeout: int, environment: dict[str, str]) -> bool:
    command = [sys.executable, str(ROOT / "scripts" / "agentarts_execute_work_item.py"),
               "--task-id", task, "--session-id", session]
    try:
        result = subprocess.run(command, cwd=ROOT, env=environment, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        defer_uncertain(api, task)
        return False
    except KeyboardInterrupt:
        defer_uncertain(api, task)
        raise
    return result.returncode == 0


def dispatch(api: Api, owner: str, execute, *, once: bool = False, dry_run: bool = False,
             max_tasks: int = 0, interval: float = 5, idle_timeout: float = 0) -> int:
    completed = 0
    idle_since = time.monotonic()
    reported_idle = False
    while True:
        task = next_task(api, owner)
        if dry_run:
            print("queued_task=" + (task or "none"), flush=True)
            return 0
        if task is None:
            if not reported_idle:
                print("worker_idle=true", flush=True)
                reported_idle = True
            if once or (idle_timeout and time.monotonic() - idle_since >= idle_timeout):
                return 0
            time.sleep(interval)
            continue
        print("worker_dispatch=" + task, flush=True)
        if not execute(task):
            print("worker_stopped=execution_needs_review", flush=True)
            return 1
        completed += 1
        print("worker_completed=" + str(completed), flush=True)
        if once or (max_tasks and completed >= max_tasks):
            return 0
        idle_since = time.monotonic()
        reported_idle = False


def main() -> int:
    settings = local_settings(ROOT / ".env.agentarts")
    local = local_settings(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-id", default=settings.get("AGENTARTS_EXECUTION_OWNER_ID"))
    parser.add_argument("--session-id", default=settings.get("AGENTARTS_BROWSER_SESSION_ID"))
    parser.add_argument("--once", action="store_true", help="Handle at most one queued task and exit")
    parser.add_argument("--dry-run", action="store_true", help="Read queue only; never claim or execute")
    parser.add_argument("--max-tasks", type=int, default=0, help="Stop after N successes; 0 means continuous")
    parser.add_argument("--poll-seconds", type=float, default=5)
    parser.add_argument("--idle-timeout", type=float, default=0)
    parser.add_argument("--task-timeout", type=int, default=300)
    args = parser.parse_args()
    if not re.fullmatch(r"usr_[A-Za-z0-9]{20,30}", args.owner_id or ""):
        parser.error("Set --owner-id / AGENTARTS_EXECUTION_OWNER_ID to the cloud browser's signed-in user")
    if args.max_tasks < 0 or args.poll_seconds < 2 or args.idle_timeout < 0 or args.task_timeout < 30:
        parser.error("Invalid worker limits")
    internal_key = os.environ.get("INTERNAL_API_KEY") or local.get("INTERNAL_API_KEY")
    if not internal_key:
        parser.error("INTERNAL_API_KEY is missing from process environment or local .env")
    api = Api("http://127.0.0.1:8080", internal_key)
    options = dict(once=args.once, dry_run=args.dry_run, max_tasks=args.max_tasks,
                   interval=args.poll_seconds, idle_timeout=args.idle_timeout)
    if args.dry_run:
        return dispatch(api, args.owner_id, None, **options)
    try:
        session_id = str(uuid.UUID(args.session_id or ""))
    except ValueError:
        parser.error("Set --session-id / AGENTARTS_BROWSER_SESSION_ID to an authenticated cloud session")
    required = ("AGENTARTS_INVOCATION_URL", "AGENTARTS_RUNTIME_API_KEY", "AGENTARTS_RUNTIME_VERSION",
                "AGENTARTS_REGION", "AGENTARTS_BROWSER_NAME", "AGENTARTS_BROWSER_DATA_ENDPOINT",
                "HUAWEICLOUD_SDK_BROWSER_API_KEY", "SENSE2ACT_PUBLIC_BASE_URL")
    missing = [key for key in required if not settings.get(key)]
    if missing:
        parser.error("Missing .env.agentarts fields: " + ", ".join(missing))
    environment = {**os.environ, "INTERNAL_API_KEY": internal_key, "PYTHONUTF8": "1"}
    with session_lock(session_id, ROOT / ".venv"):
        print("worker_started=true owner=" + args.owner_id, flush=True)
        with WorkerHeartbeat(api,args.owner_id) as heartbeat:
            return dispatch(api, args.owner_id,
                lambda task: heartbeat.execute(lambda item: run_one(api,item,session_id,args.task_timeout,environment),task), **options)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("worker_stopped=operator_interrupt", flush=True)
        raise SystemExit(130)
    except Exception as exc:
        # Do not print provider responses, URLs, tokens, or command environment.
        print("worker_stopped=" + type(exc).__name__, file=sys.stderr)
        raise SystemExit(1)
