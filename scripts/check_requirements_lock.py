"""Diff requirements.lock.txt against the installed environment.

The lock file is what Docker/CI install from, so it must match what is actually
pinned in requirements.txt and installed in the venv.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "backend" / "requirements.lock.txt"
REQ = ROOT / "backend" / "requirements.txt"
PY = sys.executable
# POSIX-only packages that legitimately live in the lock (uvloop arrives via
# uvicorn[standard] on Linux). They can never install on Windows, so skip them
# when checking locally — CI runs on Linux and still checks them.
POSIX_ONLY = {"uvloop"}


def freeze() -> dict[str, str]:
    out = subprocess.run([PY, "-m", "pip", "freeze"], capture_output=True, text=True).stdout
    pins: dict[str, str] = {}
    for line in out.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "-")):
            continue
        name, _, ver = line.partition("==")
        if ver:
            pins[name.lower().replace("_", "-")] = ver
    return pins


def main() -> int:
    installed = freeze()

    lock_lines = [
        ln.strip()
        for ln in LOCK.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    locked: dict[str, str] = {}
    for ln in lock_lines:
        name, _, ver = ln.partition("==")
        locked[name.lower().replace("_", "-")] = ver

    req_lines = [
        ln.strip()
        for ln in REQ.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.startswith("#")
    ]
    required: dict[str, str] = {}
    for ln in req_lines:
        base = ln.split("[")[0]
        name, _, ver = base.partition("==")
        if ver:
            required[name.lower().replace("_", "-")] = ver

    problems: list[str] = []

    # 1) requirements.txt pins must be satisfied by the lock
    for name, ver in sorted(required.items()):
        if name not in locked:
            problems.append(f"MISSING from lock: {name}=={ver}")
        elif locked[name] != ver:
            problems.append(f"LOCK MISMATCH: lock has {name}=={locked[name]}, requirements pins {ver}")

    # 2) lock must match the installed environment
    for name, ver in sorted(locked.items()):
        if sys.platform == "win32" and name in POSIX_ONLY:
            continue  # cannot exist in a Windows venv; checked on Linux CI
        if name not in installed:
            problems.append(f"LOCKED but not installed: {name}=={ver}")
        elif installed[name] != ver:
            problems.append(f"STALE lock: {name}=={ver} installed as {installed[name]}")

    # 3) installed top-level pins missing from the lock (transitive drift)
    for name, ver in sorted(installed.items()):
        if name not in locked and name in required:
            problems.append(f"installed but not locked: {name}=={ver}")

    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"LOCK OK — {len(locked)} pins match requirements.txt and the installed environment")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
