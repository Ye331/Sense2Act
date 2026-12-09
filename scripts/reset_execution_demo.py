"""Inspect or remove one seed-analyst demo execution and its open work item.

Dry-run is the default. This never removes the source document, investigation,
report, trust evidence, or any item that has received a response.
"""
from __future__ import annotations

import argparse
import re
import subprocess


def sql(task_id: str, apply: bool) -> str:
    target = f"""SELECT e.id, e.status, count(w.id)::int AS item_count,
       count(w.id) FILTER (WHERE w.status <> 'open')::int AS changed_items,
       count(r.id)::int AS response_count
FROM agent_executions e
JOIN users u ON u.id=e.requested_by
LEFT JOIN work_items w ON w.execution_id=e.id
LEFT JOIN work_item_responses r ON r.work_item_id=w.id
WHERE e.id='{task_id}' AND u.email='analyst@sense2act.local'
GROUP BY e.id,e.status"""
    if not apply:
        return "BEGIN TRANSACTION READ ONLY;\n" + target + ";\nROLLBACK;\n"
    return "BEGIN;\nSELECT id FROM agent_executions WHERE id='"+task_id+"' FOR UPDATE;\nSELECT execution_id FROM agent_plans WHERE execution_id='"+task_id+"' FOR UPDATE;\nCREATE TEMP TABLE demo_reset_target ON COMMIT DROP AS\n" + target + ";\n" + f"""
SELECT id,status,item_count,changed_items,response_count FROM demo_reset_target;
DO $guard$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM demo_reset_target) THEN
    RAISE EXCEPTION 'Execution is not owned by the seed analyst';
  END IF;
  IF EXISTS (SELECT 1 FROM demo_reset_target WHERE status IN ('running','verifying','waiting_investigation')
      OR item_count > 1 OR changed_items > 0 OR response_count > 0) THEN
    RAISE EXCEPTION 'Execution is active or its business record has been handled';
  END IF;
  IF EXISTS (SELECT 1 FROM agent_plans WHERE execution_id='{task_id}' AND state IN ('queued','running','waiting_investigation')) THEN
    RAISE EXCEPTION 'Planning is active; cancel the task before resetting';
  END IF;
END $guard$;
DELETE FROM execution_artifacts WHERE execution_id='{task_id}';
DELETE FROM work_items WHERE execution_id='{task_id}';
DELETE FROM execution_events WHERE execution_id='{task_id}';
DELETE FROM agent_executions WHERE id='{task_id}';
COMMIT;
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("task_id")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    args = parser.parse_args()
    if not re.fullmatch(r"exe_[A-Z0-9]{20,30}", args.task_id):
        raise SystemExit("Invalid task ID")
    if args.apply and args.confirm != args.task_id:
        raise SystemExit("--apply requires --confirm with the exact task ID")
    command = ["docker", "compose", "exec", "-T", "postgres", "sh", "-lc",
               'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1']
    result = subprocess.run(command, input=sql(args.task_id, args.apply), text=True,
                            capture_output=True, check=False)
    if result.returncode:
        raise SystemExit("Reset inspection failed: " + (result.stderr or "psql error")[:500])
    print(result.stdout)
    print("reset_applied=" + str(args.apply).lower())


if __name__ == "__main__":
    main()
