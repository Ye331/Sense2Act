"""Build a reviewed archive from the isolated s2a_portable_export_20261210 DB.

Maintainer only. Never targets the working database or commits the output.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo-data"
DB = "s2a_portable_export_20261210"
COMPOSE = ["docker", "compose", "-f", "docker-compose.yml"]
KEY = re.compile(r"(?:ev_[0-9a-f]{64}|[0-9a-f]{64}\.html)\Z")


def run(*args: str, input_text: str | None = None, capture: bool = False) -> str:
    result = subprocess.run([*COMPOSE, *args], cwd=ROOT, input=input_text,
                            text=True, capture_output=True, check=True)
    if not capture and result.stdout.strip():
        print(result.stdout.strip())
    return result.stdout


def sql(statement: str) -> str:
    return run("exec", "-T", "postgres", "psql", "-U", "sense2act", "-d", DB,
               "-v", "ON_ERROR_STOP=1", "-At", capture=True, input_text=statement)


def main() -> None:
    if sql("select current_database();").strip() != DB:
        raise RuntimeError("Refusing to export from a non-isolated database")
    sql((ROOT / "scripts" / "prepare_portable_demo.sql").read_text(encoding="utf-8"))
    # Make previous local account credentials unusable in the distributable dump.
    for email in ("admin@sense2act.local", "analyst@sense2act.local", "viewer@sense2act.local"):
        impossible_hash = "{pbkdf2}" + (secrets.token_bytes(16) + secrets.token_bytes(32)).hex()
        sql(f"UPDATE users SET password_hash='{impossible_hash}' WHERE email='{email}';")
    accounts = sql("SELECT count(*) FROM users;").strip()
    if accounts != "3":
        raise RuntimeError(f"Expected exactly 3 local demo accounts, found {accounts}")

    OUT.mkdir(exist_ok=True)
    snaps = OUT / "snapshots"
    snaps.mkdir(exist_ok=True)
    keys = sorted(set(sql("SELECT snapshot_key FROM evidences WHERE snapshot_key IS NOT NULL "
                          "UNION SELECT snapshot_key FROM documents WHERE snapshot_key IS NOT NULL;").splitlines()))
    if not keys or any(not KEY.fullmatch(key) for key in keys):
        raise RuntimeError("Unexpected snapshot key in selected records")
    for key in keys:
        subprocess.run([*COMPOSE, "cp", f"api:/app/snapshots/{key}", str(snaps / key)],
                       cwd=ROOT, capture_output=True, check=True)

    dump_in_container = "/tmp/s2a-portable-accepted-cases.dump"
    run("exec", "-T", "postgres", "pg_dump", "-U", "sense2act", "-Fc", "-f",
        dump_in_container, DB)
    dump = OUT / "accepted-cases-20261210.dump"
    subprocess.run([*COMPOSE, "cp", f"postgres:{dump_in_container}", str(dump)],
                   cwd=ROOT, capture_output=True, check=True)
    inventory = sql("SELECT 'reports',count(*) FROM reports UNION ALL "
                    "SELECT 'investigations',count(*) FROM investigations UNION ALL "
                    "SELECT 'business_documents',count(*) FROM business_documents UNION ALL "
                    "SELECT 'media_reviews',count(*) FROM media_reviews UNION ALL "
                    "SELECT 'evidences',count(*) FROM evidences;")
    manifest = {
        "database": dump.name, "sha256": hashlib.sha256(dump.read_bytes()).hexdigest(),
        "snapshot_count": len(keys), "snapshots": {
            key: hashlib.sha256((snaps / key).read_bytes()).hexdigest() for key in keys},
        "inventory": dict(line.split("|", 1) for line in inventory.splitlines()),
        "scope": "Apple, Amazon, Nantong accepted cases; saved evidence and documents only",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared {dump.name}, {len(keys)} snapshots; inventory {manifest['inventory']}")


if __name__ == "__main__":
    main()
