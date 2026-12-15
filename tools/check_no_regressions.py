#!/usr/bin/env python3
"""Prove the working tree adds no new backend test failures.

Runs the backend pytest suite twice with a throwaway SQLite database — once in
the working tree, once in a pristine ``git archive HEAD`` copy (in a temp dir) —
and compares the set of FAILED/ERROR test ids. Pre-existing failures are
expected and allowed; a failure that only appears in the working tree is a
regression and fails this check.

Prints ``NO NEW TEST FAILURES`` on success.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND = REPO_ROOT / "backend"
TEST_ENV = {
    "ALLOW_SQLITE_FALLBACK": "true",
    "LICENSE_ENFORCEMENT_ENABLED": "false",
}
FAILURE_RE = re.compile(r"^(?:FAILED|ERROR)\s+(\S+)", re.MULTILINE)


def run_suite(cwd: Path, db_name: str) -> tuple[int, set[str]]:
    env = dict(os.environ)
    env.update(TEST_ENV)
    env["DATABASE_URL"] = f"sqlite:///./{db_name}"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-q", "--tb=no", "-p", "no:cacheprovider"],
        cwd=str(cwd), env=env, capture_output=True, text=True, timeout=1800,
    )
    failures = set(FAILURE_RE.findall(proc.stdout + proc.stderr))
    if not failures and proc.returncode not in (0, 1):
        # 0 = all passed, 1 = tests ran and some failed; anything else is an error.
        print(f"pytest in {cwd} exited {proc.returncode}; cannot compare.")
        print((proc.stdout + proc.stderr)[-2000:])
        raise SystemExit(2)
    return proc.returncode, failures


def main() -> int:
    archive_root = Path(tempfile.mkdtemp(prefix="bgc_baseline_"))
    try:
        tar = subprocess.run(
            ["git", "archive", "HEAD"],
            cwd=str(REPO_ROOT), capture_output=True, timeout=120,
        )
        if tar.returncode != 0:
            print("could not read HEAD via git archive:")
            print(tar.stderr.decode(errors="replace"))
            return 2
        untar = subprocess.run(
            ["tar", "-x", "-C", str(archive_root)],
            input=tar.stdout, timeout=120,
        )
        if untar.returncode != 0:
            print("could not extract the HEAD archive")
            return 2

        base_code, base_failures = run_suite(archive_root / "backend", "_baseline_suite.db")
        head_code, head_failures = run_suite(BACKEND, "_current_suite.db")
    finally:
        shutil.rmtree(archive_root, ignore_errors=True)

    print(f"HEAD baseline: {len(base_failures)} failing/erroring tests (exit {base_code})")
    print(f"working tree:  {len(head_failures)} failing/erroring tests (exit {head_code})")

    new_failures = sorted(head_failures - base_failures)
    if new_failures:
        print("FAILED: the working tree introduced new failures:")
        for name in new_failures:
            print("  - " + name)
        return 1
    print(f"identical failure set; no regression ({len(head_failures)} pre-existing failures allowed)")
    print("NO NEW TEST FAILURES")
    return 0


if __name__ == "__main__":
    sys.exit(main())
