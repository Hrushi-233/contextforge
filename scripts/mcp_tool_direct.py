"""Narrowing MCP hang: call FastMCP's tool manager directly (no subprocess).

If this works fast -> problem is in stdio transport/subprocess.
If this hangs     -> problem is in FastMCP tool execution path.
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("CONTEXTFORGE_MCP_DEMO_WORKSPACE", "AIOps Research")
sys.path.insert(0, str(ROOT / "mcp_server"))
sys.path.insert(0, str(ROOT / "backend"))

from server import mcp  # noqa: E402  (server.py sets offline env before tools import)


async def timed(label, coro, timeout=180):
    t0 = time.perf_counter()
    try:
        result = await asyncio.wait_for(coro, timeout=timeout)
        print(f"{label}: OK in {time.perf_counter()-t0:.1f}s", flush=True)
        return result
    except asyncio.TimeoutError:
        print(f"{label}: TIMEOUT after {timeout}s", flush=True)
        return None
    except Exception as exc:
        print(f"{label}: EXC {type(exc).__name__}: {exc} after {time.perf_counter()-t0:.1f}s",
              flush=True)
        return None


async def main() -> int:
    # discover the tool manager API
    tm = getattr(mcp, "_tool_manager", None)
    print("tool manager:", type(tm).__name__ if tm else "MISSING", flush=True)
    if tm is None:
        print("attrs:", [a for a in dir(mcp) if "tool" in a.lower()], flush=True)
        return 1

    res = await timed("list_documents", tm.call_tool("list_documents", {"limit": 3}))
    print("  ->", str(res)[:300], flush=True)

    res = await timed(
        "search_documents",
        tm.call_tool(
            "search_documents",
            {"query": "F1 score of AutoRemed", "top_k": 3, "strategy": "hybrid_rerank"},
        ),
        timeout=240,
    )
    print("  ->", str(res)[:600], flush=True)
    return 0 if res is not None else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
