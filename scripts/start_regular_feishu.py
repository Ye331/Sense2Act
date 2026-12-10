"""Enable Feishu task execution and AI drafting in the regular local Compose project.

Uses existing ignored .env credentials first, then ignored .env.portable credentials.
Never writes, prints, or passes secrets as command-line arguments.
"""
from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return dict(line.split('=', 1) for line in path.read_text(encoding='utf-8').splitlines()
                if line and not line.lstrip().startswith('#') and '=' in line)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Only validate local configuration; do not start services')
    parser.add_argument('--resume-pending', action='store_true', help='Explicitly resume already queued Feishu work')
    args = parser.parse_args()
    regular, portable = read_env(ROOT / '.env'), read_env(ROOT / '.env.portable')
    env = os.environ.copy()
    names = ('FEISHU_APP_ID', 'FEISHU_APP_SECRET', 'FEISHU_ASSIGNEE_OPEN_ID',
             'FEISHU_ASSIGNEES_JSON', 'FEISHU_TASKLIST_GUID', 'DEEPSEEK_API_KEY',
             'DEEPSEEK_BASE_URL', 'DEEPSEEK_MODEL')
    for name in names:
        value = env.get(name) or regular.get(name) or portable.get(name)
        if value:
            env[name] = value
    missing = [name for name in ('FEISHU_APP_ID', 'FEISHU_APP_SECRET', 'DEEPSEEK_API_KEY') if not env.get(name)]
    if missing:
        raise SystemExit('Missing local settings: ' + ', '.join(missing))
    if not env.get('FEISHU_ASSIGNEE_OPEN_ID') and not env.get('FEISHU_ASSIGNEES_JSON'):
        raise SystemExit('Configure at least one real Feishu assignee open_id before starting.')
    env['SENSE2ACT_FEISHU_ENABLED'] = 'true'
    if args.check:
        print('Regular Feishu configuration is complete; no services were started.')
        return

    def compose(*parts: str, capture: bool = False) -> str:
        result = subprocess.run(['docker', 'compose', '--profile', 'feishu', '--profile', 'intake', *parts], cwd=ROOT, env=env,
                                text=True, capture_output=capture, check=True)
        return result.stdout.strip() if capture else ''

    compose('up', '-d', '--build', '--wait', 'api', 'frontend')
    db_user = regular.get('POSTGRES_USER') or 'sense2act'
    db_name = regular.get('POSTGRES_DB') or 'sense2act'
    query = "SELECT (SELECT count(*) FROM feishu_task_exports WHERE status IN ('queued','running')) + (SELECT count(*) FROM feishu_task_drafts WHERE status IN ('queued','running')) + (SELECT count(*) FROM agent_task_intakes WHERE status IN ('queued','running'));"
    pending = int(compose('exec', '-T', 'postgres', 'psql', '-U', db_user, '-d', db_name,
                          '-At', '-c', query, capture=True))
    if pending and not args.resume_pending:
        raise SystemExit(f'{pending} Feishu task/draft item(s) are pending. Inspect them before --resume-pending.')
    compose('up', '-d', '--build', 'feishu-worker', 'feishu-draft-worker', 'task-intake-worker')
    running = set(compose('ps', '--status', 'running', '--services', 'feishu-worker', 'feishu-draft-worker', 'task-intake-worker', capture=True).splitlines())
    if running != {'feishu-worker', 'feishu-draft-worker', 'task-intake-worker'}:
        raise RuntimeError('Feishu and task-intake services did not all start; inspect local container logs.')
    print('Regular environment Feishu and task-intake workers started. Open the usual Sense2Act page.')


if __name__ == '__main__':
    main()
