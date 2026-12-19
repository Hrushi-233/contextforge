"""In-process diagnostic: call every MCP tool function directly with timing."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mcp_server"))
sys.path.insert(0, str(ROOT / "backend"))

import tools as T  # noqa: E402

calls = [
    ("workspace_info_scope", lambda: T.SCOPE.resolve()),
    ("list_documents", lambda: T.list_documents(limit=10)),
    ("get_document_metadata", lambda: T.get_document_metadata(1)),
    ("search_documents", lambda: T.search_documents("F1 score of AutoRemed", top_k=3)),
    ("get_source_passage", lambda: T.get_source_passage(chunk_uid="d1c0")),
    ("get_page_text", lambda: T.get_page_text(1, page_number=1)),
    ("compare_document_evidence", lambda: T.compare_document_evidence(
        "evaluation metrics", "1,2")),
]

for name, fn in calls:
    t0 = time.perf_counter()
    try:
        out = fn()
        ok = out.get("ok") if isinstance(out, dict) else "n/a"
        print(f"{name}: {time.perf_counter()-t0:.1f}s ok={ok}", flush=True)
    except Exception as exc:
        print(f"{name}: {time.perf_counter()-t0:.1f}s EXC {type(exc).__name__}: {exc}",
              flush=True)
