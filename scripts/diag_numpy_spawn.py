"""Bisect: why does `import numpy` hang when a process is spawned like MCP does?

Runs the same one-liner under several spawn conditions and reports which one
blocks. Each attempt has a 40s timeout.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time

PY = sys.executable
CODE = (
    "import time\n"
    "t0 = time.time()\n"
    "import numpy\n"
    "print('numpy-ok %.1fs' % (time.time() - t0), flush=True)\n"
)

FULL_ENV = dict(os.environ)
FULL_ENV["PYTHONPATH"] = r"C:\Users\rishi\contextforge\backend"


def sync(label: str, **kw) -> None:
    t0 = time.time()
    base = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
    }
    base.update(kw)
    try:
        p = subprocess.Popen([PY, "-c", CODE], **base)
        out, err = p.communicate(timeout=40)
        print(
            f"[{label}] rc={p.returncode} {time.time()-t0:.1f}s "
            f"out={out.strip()!r} err={err.strip()[-160:]!r}",
            flush=True,
        )
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        print(f"[{label}] TIMEOUT after 40s", flush=True)


async def anyio_test(label: str, **kw) -> None:
    import anyio

    t0 = time.time()
    try:
        with anyio.fail_after(40):
            proc = await anyio.open_process([PY, "-c", CODE], **kw)
            first = b""
            try:
                while b"\n" not in first:
                    chunk = await proc.stdout.receive()
                    if not chunk:
                        break
                    first += chunk
            except anyio.EndOfStream:
                pass
            await proc.wait()
            print(f"[{label}] {time.time()-t0:.1f}s out={first.strip()!r}", flush=True)
    except TimeoutError:
        print(f"[{label}] TIMEOUT after 40s", flush=True)


async def main() -> None:
    print("python:", PY, flush=True)

    # 1) plain console-equivalent pipes
    sync("1 plain-pipes")

    # 2) CREATE_NO_WINDOW (what mcp's create_windows_process uses)
    sync("2 CREATE_NO_WINDOW", creationflags=subprocess.CREATE_NO_WINDOW)

    # 3) stdin from devnull (rule out stdin-read blocking)
    sync("3 devnull-stdin", stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

    # 4) full env like the mcp client builds
    sync("4 full-env+NOWIN", env=FULL_ENV, creationflags=subprocess.CREATE_NO_WINDOW)

    # 5) anyio open_process exactly like mcp stdio_client (no flags)
    await anyio_test("5 anyio-plain")

    # 6) anyio + CREATE_NO_WINDOW (exact mcp path)
    await anyio_test(
        "6 anyio+NOWIN",
        env=FULL_ENV,
        creationflags=subprocess.CREATE_NO_WINDOW,
        stderr=subprocess.PIPE,
    )


if __name__ == "__main__":
    asyncio.run(main())
