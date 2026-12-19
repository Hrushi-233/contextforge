"""MCP client demo: connect to the ContextForge MCP server and exercise tools.

Runs the server as a subprocess over stdio using the official MCP client SDK.
Prints structured results so the demo can be verified without a chat client.

Usage:
    python scripts/mcp_client_demo.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
SERVER = ROOT / "mcp_server" / "server.py"

sys.path.insert(0, str(BACKEND))


def _p(label: str, data) -> None:
    text = json.dumps(data, ensure_ascii=False, default=str, indent=2)
    if len(text) > 1500:
        text = text[:1500] + "\n... (truncated)"
    print(f"\n--- {label} ---\n{text}")


async def main() -> int:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    env["PYTHONPATH"] = str(BACKEND) + os.pathsep + env.get("PYTHONPATH", "")
    env.setdefault("CONTEXTFORGE_MCP_DEMO_WORKSPACE", "AIOps Research")

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER)],
        env=env,
    )

    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            failures: list[str] = []

            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            print("Connected. Tools:", names)
            if "search_documents" not in names:
                print("FAIL: search_documents missing")
                return 1

            async def call(name: str, args: dict, expect_ok: bool = True):
                res = await session.call_tool(name, args)
                # MCP returns content blocks; join text parts
                texts = [
                    b.text for b in res.content if getattr(b, "type", "") == "text"
                ]
                raw = "\n".join(texts)
                structured = getattr(res, "structuredContent", None) or getattr(
                    res, "structured_content", None
                )
                if structured is not None:
                    parsed = structured
                else:
                    try:
                        parsed = json.loads(raw)
                    except json.JSONDecodeError:
                        parsed = {"raw": raw, "isError": res.isError}
                if expect_ok and (res.isError or parsed.get("ok") is False):
                    failures.append(f"{name}: {str(parsed)[:300]}")
                return parsed

            _p("workspace_info", await call("workspace_info", {}))
            docs = await call("list_documents", {"limit": 10})
            _p("list_documents", docs)

            search = await call(
                "search_documents",
                {"query": "F1 score of AutoRemed action selection", "top_k": 3},
            )
            _p("search_documents", search)

            if search.get("ok") and search.get("result", {}).get("results"):
                top = search["result"]["results"][0]
                uid = top.get("chunk_uid") or top.get("id")
                _p("get_source_passage", await call("get_source_passage", {"chunk_uid": uid}))
                _p(
                    "get_page_text",
                    await call(
                        "get_page_text",
                        {"document_id": top.get("document_id"), "page_number": top.get("page_number") or 1},
                    ),
                )

            _p(
                "compare_document_evidence",
                await call(
                    "compare_document_evidence",
                    {"query": "evaluation metrics", "document_ids": "1,2"},
                ),
            )

            # security: bad arguments must fail cleanly, not crash the server
            bad = await call("get_source_passage", {}, expect_ok=False)
            _p("invalid args (expected ok:false)", bad)
            if bad.get("ok") is not False:
                failures.append("get_source_passage with no args should return ok:false")

            if failures:
                print(f"\nMCP CLIENT DEMO FAILED: {len(failures)} failure(s)")
                for f in failures:
                    print("  -", f)
                return 1
            print("\nMCP CLIENT DEMO PASSED")
            return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
