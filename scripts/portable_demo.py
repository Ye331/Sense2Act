"""Run the accepted-case demo in an isolated Docker Compose project.

Requires Docker Desktop / Docker Compose v2 and Python 3.10+. Never touches the
normal Sense2Act Compose project or its PostgreSQL volume.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "demo-data"
ENV = ROOT / ".env.portable"
PROJECT = "sense2act-portable"
ACCOUNT_EMAILS = ("admin@sense2act.local", "analyst@sense2act.local", "viewer@sense2act.local")
ACCEPTED_REPORTS = ("rep_01M9D85EYB42G3R8Y45RBB4BSF", "rep_01M9D8A1ZQAKC56HSK0JBS3T2R", "rep_01M9B3R5A2Q9EZHHRPYRFPM0WW")
COMPOSE = ["docker", "compose", "--project-name", PROJECT, "--env-file", str(ENV),
           "-f", "docker-compose.yml", "-f", "docker-compose.portable.yml"]
INTERACTIVE = ["-f", "docker-compose.interactive.yml"]


def run(*args: str, input_text: str | None = None, capture: bool = False,
        interactive: bool = False, feishu: bool = False) -> str:
    result = subprocess.run([*COMPOSE, *(INTERACTIVE if interactive else []), *(['--profile', 'intake'] if interactive else []), *(['--profile', 'feishu'] if feishu else []), *args], cwd=ROOT, input=input_text,
                            text=True, capture_output=capture, check=True)
    return result.stdout if capture else ""


def psql(statement: str) -> str:
    return run("exec", "-T", "postgres", "psql", "-U", "sense2act", "-d", "sense2act",
               "-v", "ON_ERROR_STOP=1", "-At", input_text=statement, capture=True).strip()


def read_env() -> dict[str, str]:
    return dict(line.split("=", 1) for line in ENV.read_text(encoding="utf-8").splitlines()
                if line and not line.startswith("#") and "=" in line)


def setup_env() -> None:
    if ENV.exists():
        missing = [key for key in ('FEISHU_APP_ID', 'FEISHU_APP_SECRET',
                                    'FEISHU_ASSIGNEE_OPEN_ID', 'FEISHU_ASSIGNEES_JSON', 'FEISHU_TASKLIST_GUID')
                   if key not in read_env()]
        if missing:
            current = ENV.read_bytes()
            newline = b'\r\n' if b'\r\n' in current else b'\n'
            addition = (b'' if not current or current.endswith((b'\n', b'\r')) else newline)
            addition += newline.join(f'{key}='.encode('ascii') for key in missing) + newline
            with ENV.open('ab') as stream:
                stream.write(addition)
            print('Added missing Feishu settings to .env.portable: ' + ', '.join(missing))
        return
    values = {
        "POSTGRES_USER": "sense2act", "POSTGRES_DB": "sense2act",
        "POSTGRES_PASSWORD": secrets.token_urlsafe(24),
        "JWT_SECRET": secrets.token_urlsafe(48),
        "INTERNAL_API_KEY": secrets.token_urlsafe(32),
        "SEED_ADMIN_PASSWORD": secrets.token_urlsafe(15),
        "SEED_ANALYST_PASSWORD": secrets.token_urlsafe(15),
        "SEED_VIEWER_PASSWORD": secrets.token_urlsafe(15),
        "PORTABLE_WEB_PORT": "15200", "PORTABLE_API_PORT": "18080",
        "DEEPSEEK_API_KEY": "", "DEEPSEEK_BASE_URL": "https://api.deepseek.com",
        "FEISHU_APP_ID": "", "FEISHU_APP_SECRET": "",
        "FEISHU_ASSIGNEE_OPEN_ID": "", "FEISHU_ASSIGNEES_JSON": "", "FEISHU_TASKLIST_GUID": "",
    }
    with ENV.open("x", encoding="utf-8") as stream:
        stream.write("# Local-only credentials for the isolated portable demo. Never commit.\n")
        stream.writelines(f"{key}={value}\n" for key, value in values.items())
    print("Created .env.portable with local demo credentials.")


def verify_package() -> dict:
    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    dump = DATA / manifest["database"]
    if dump.name != "accepted-cases-20261210.dump":
        raise RuntimeError("Unexpected archive name")
    if hashlib.sha256(dump.read_bytes()).hexdigest() != manifest["sha256"]:
        raise RuntimeError("Archive checksum mismatch")
    for key, expected in manifest["snapshots"].items():
        if not re.fullmatch(r"(?:ev_[0-9a-f]{64}|[0-9a-f]{64}\.html)", key):
            raise RuntimeError("Unsafe snapshot filename")
        if hashlib.sha256((DATA / "snapshots" / key).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Snapshot checksum mismatch: {key}")
    return manifest


def encode_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000, 32)
    return "{pbkdf2}" + (salt + digest).hex()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--interactive', action='store_true', help='Start live investigation and local DeepSeek planning')
    parser.add_argument('--resume-pending', action='store_true', help='Explicitly allow already queued planning work')
    args = parser.parse_args()
    manifest = verify_package()
    setup_env()
    settings = read_env()
    if args.interactive and not settings.get('DEEPSEEK_API_KEY'):
        raise SystemExit('Set DEEPSEEK_API_KEY in .env.portable before --interactive; no worker started.')
    feishu_settings = [settings.get('FEISHU_APP_ID', ''), settings.get('FEISHU_APP_SECRET', '')]
    if args.interactive and any(feishu_settings) and not all(feishu_settings):
        raise SystemExit('Set both FEISHU_APP_ID and FEISHU_APP_SECRET in .env.portable; no worker started.')
    if args.interactive and not all(feishu_settings):
        active = set(run('ps', '--status', 'running', '--services', capture=True).splitlines())
        if {'feishu-worker','feishu-draft-worker'} & active:
            raise SystemExit('Feishu workers are still running with previous credentials. Stop them before starting without Feishu credentials.')
    if not args.interactive:
        active = set(run('ps', '--status', 'running', '--services', capture=True).splitlines())
        workers = active.intersection({'agent', 'planning-worker', 'document-worker', 'feishu-worker', 'feishu-draft-worker', 'task-intake-worker'})
        if workers:
            raise SystemExit('Interactive workers are still running: ' + ', '.join(sorted(workers))
                             + '. Stop them before starting archive mode; the database is preserved.')
    run("up", "-d", "--wait", "postgres")
    imported = False
    # If this named volume already contains data, keep it. No implicit reset.
    if psql("SELECT to_regclass('public.reports') IS NOT NULL;") == "f":
        run("cp", str(DATA / manifest["database"]), "postgres:/tmp/accepted-cases.dump")
        run("exec", "-T", "postgres", "pg_restore", "-U", "sense2act", "-d", "sense2act",
            "--exit-on-error", "--no-owner", "--no-privileges", "/tmp/accepted-cases.dump")
        updates = "\n".join(
            f"UPDATE users SET password_hash='{encode_password(settings['SEED_' + role + '_PASSWORD'])}' "
            f"WHERE email='{email}';"
            for role, email in zip(("ADMIN", "ANALYST", "VIEWER"), ACCOUNT_EMAILS)
        )
        psql("BEGIN;\n" + updates + "\nCOMMIT;")
        imported = True
        print("Imported three accepted cases into a fresh isolated database.")
    else:
        print("Using the existing isolated demo database.")

    run("up", "-d", "--build", "api", "frontend", interactive=args.interactive)
    with tempfile.TemporaryDirectory(prefix="s2a-snapshots-") as temp_dir:
        archive = Path(temp_dir) / "snapshots.tar"
        with tarfile.open(archive, "w") as tar:
            for key in manifest["snapshots"]:
                tar.add(DATA / "snapshots" / key, arcname=key, recursive=False)
        run("cp", str(archive), "api:/tmp/snapshots.tar")
        run("exec", "-T", "api", "tar", "-xf", "/tmp/snapshots.tar", "-C", "/app/snapshots")
    count = int(psql("SELECT count(*) FROM reports;"))
    expected = int(manifest["inventory"]["reports"])
    if count < expected or (imported and count != expected):
        raise RuntimeError("Accepted report baseline does not match package")
    if psql("SELECT count(*) FROM reports WHERE id IN (" + ",".join(f"'{id}'" for id in ACCEPTED_REPORTS) + ");") != str(len(ACCEPTED_REPORTS)):
        raise RuntimeError("An accepted report is missing from the isolated demo")
    api_port = settings["PORTABLE_API_PORT"]
    for _ in range(60):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{api_port}/actuator/health", timeout=2) as response:
                if response.status == 200:
                    break
        except (OSError, TimeoutError):
            time.sleep(2)
    else:
        raise RuntimeError("API did not become healthy")
    if args.interactive:
        pending = psql("SELECT count(*) FROM agent_plans WHERE state IN ('queued','running');")
        if pending != '0' and not args.resume_pending:
            raise SystemExit(f'{pending} old planning task(s) are queued or running. Inspect them, then retry with --resume-pending.')
        feishu_pending = psql("SELECT count(*) FROM feishu_task_exports WHERE status IN ('queued','running');")
        if feishu_pending != '0' and not args.resume_pending:
            raise SystemExit(f'{feishu_pending} old Feishu task(s) are queued or running. Inspect them, then retry with --resume-pending.')
        draft_pending = psql("SELECT count(*) FROM feishu_task_drafts WHERE status IN ('queued','running');")
        if draft_pending != '0' and not args.resume_pending:
            raise SystemExit(f'{draft_pending} old Feishu draft(s) are queued or running. Inspect them, then retry with --resume-pending.')
        intake_pending = psql("SELECT count(*) FROM agent_task_intakes WHERE status IN ('queued','running');")
        if intake_pending != '0' and not args.resume_pending:
            raise SystemExit(f'{intake_pending} task intake(s) are queued or running. Inspect them, then retry with --resume-pending.')
        run('up', '-d', '--build', 'agent', 'planning-worker', 'document-worker', interactive=True)
        state = run('ps', '--status', 'running', '--services', 'agent', 'planning-worker', 'document-worker',
                    interactive=True, capture=True).splitlines()
        if set(state) != {'agent', 'planning-worker', 'document-worker'}:
            raise RuntimeError('Interactive worker containers are not all running')
        print('Interactive investigation, local planning and document workers started.')
        run('up', '-d', '--build', 'task-intake-worker', interactive=True, feishu=False)
        if all(feishu_settings):
            run('up', '-d', '--build', 'feishu-worker', 'feishu-draft-worker', interactive=True, feishu=True)
            feishu_state = run('ps', '--status', 'running', '--services', 'feishu-worker', 'feishu-draft-worker',
                               interactive=True, feishu=True, capture=True).splitlines()
            if set(feishu_state) != {'feishu-worker', 'feishu-draft-worker'}:
                raise RuntimeError('Feishu task and draft workers did not start')
            print('Feishu task and draft workers started; task readiness depends on authenticated heartbeats.')
    print(f"Open http://127.0.0.1:{settings['PORTABLE_WEB_PORT']}/")
    print("Analyst login: analyst@sense2act.local; password: SEED_ANALYST_PASSWORD in .env.portable")
    print("Historical reports, verification records and saved Markdown documents are available.")


if __name__ == "__main__":
    main()
