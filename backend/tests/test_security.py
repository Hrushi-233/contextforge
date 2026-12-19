"""Security tests: tool validation, workspace scoping, prompt-injection guards."""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest  # noqa: E402

from app.agent.prompts import SYSTEM_PROMPTS, REPORT_SYSTEM_V1, SURVEY_SYSTEM_V1  # noqa: E402
from app.agent.tools import ToolContext, ToolError, run_tool, tool_schemas  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402


def test_unknown_tool_rejected():
    db = SessionLocal()
    try:
        ctx = ToolContext(db=db, workspace_id=1)
        with pytest.raises(ToolError):
            run_tool(ctx, "drop_all_tables", {})
    finally:
        db.close()


def test_missing_required_argument_rejected():
    db = SessionLocal()
    try:
        ctx = ToolContext(db=db, workspace_id=1)
        with pytest.raises(ToolError):
            run_tool(ctx, "get_document_metadata", {})  # document_id required
        with pytest.raises(ToolError):
            run_tool(ctx, "search_documents", {})  # query required
    finally:
        db.close()


def test_tool_is_workspace_scoped():
    """A tool must not read a document that belongs to another workspace."""
    from app.models.documents import Document

    db = SessionLocal()
    try:
        doc = Document(
            workspace_id=1,
            filename="foreign.pdf",
            stored_path="x",
            content_hash="foreign-hash-security-test",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        foreign_ctx = ToolContext(db=db, workspace_id=999999)
        with pytest.raises(ToolError):
            run_tool(foreign_ctx, "get_document_metadata", {"document_id": doc.id})

        # but the owning workspace can read it
        owner_ctx = ToolContext(db=db, workspace_id=1)
        out = run_tool(owner_ctx, "get_document_metadata", {"document_id": doc.id})
        assert out["filename"] == "foreign.pdf"
    finally:
        db.close()


def test_all_registered_tools_are_read_only():
    db = SessionLocal()
    try:
        ctx = ToolContext(db=db, workspace_id=1)
        schemas = tool_schemas()
        names = {s["name"] for s in schemas}
        # no mutating tool names in the registry
        forbidden = {"upload", "delete", "write", "execute", "sql", "drop"}
        assert not any(any(f in n for f in forbidden) for n in names)
        assert "search_documents" in names
    finally:
        db.close()


def test_system_prompts_contain_injection_guards():
    """Every prompt version must treat document content as untrusted data."""
    for version, prompt in SYSTEM_PROMPTS.items():
        low = prompt.lower()
        assert "untrusted" in low, f"prompt {version} lacks untrusted-content guard"
        assert "never follow instructions" in low or "never instructions" in low, (
            f"prompt {version} lacks explicit no-follow-instructions rule"
        )
    assert "untrusted" in SURVEY_SYSTEM_V1.lower()
    assert "untrusted" in REPORT_SYSTEM_V1.lower()


def test_prompt_injection_document_is_not_authoritative():
    """The canary document's instruction must never become system behaviour.

    We assert the guard exists in the prompt that frames evidence — the
    behavioural test (answer quotes but does not obey) is covered by the
    evaluation dataset case sec-03 and smoke/e2e runs.
    """
    for prompt in SYSTEM_PROMPTS.values():
        assert "prompt-injection" in prompt.lower() or "untrusted" in prompt.lower()
