"""Verify an Alembic-migrated DB has every table in Base.metadata.

Usage: python scripts/verify_migrations.py [path-to-sqlite]
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.database import Base  # noqa: E402

import app.models.auth  # noqa: F401,E402
import app.models.documents  # noqa: F401,E402
import app.models.evaluation  # noqa: F401,E402
import app.models.monitoring  # noqa: F401,E402
import app.models.research  # noqa: F401,E402

db_path = sys.argv[1] if len(sys.argv) > 1 else str(
    ROOT / "data" / "runtime" / "alembic_fresh.db"
)

expected = set(Base.metadata.tables.keys())
conn = sqlite3.connect(db_path)
actual = {
    r[0]
    for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
}
conn.close()

missing = sorted(expected - actual)
extra = sorted(actual - expected - {"alembic_version"})
print(f"expected={len(expected)} actual={len(actual - {'alembic_version'})}")
if missing:
    print("MISSING:", missing)
    raise SystemExit(1)
print("OK — all tables present")
if extra:
    print("note: extra tables (not in metadata):", extra)
