"""Compare the real SQLite DB schema against current SQLAlchemy models.

Reports missing tables and missing columns (schema drift — e.g. a DB that was
`alembic stamp`ed without migrations ever running, or created by an older
create_all).

Usage:  python scripts/check_schema_drift.py [db_path]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import create_engine, inspect  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import Base  # noqa: E402
from app import models  # noqa: E402,F401  (register mappings)


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else settings.contextforge_database_url
    path = url.replace("sqlite:///", "", 1)
    print(f"DB: {path}")

    engine = create_engine(url)
    insp = inspect(engine)
    db_tables = {t: {c["name"] for c in insp.get_columns(t)} for t in insp.get_table_names()}

    problems: list[str] = []
    for table in sorted(Base.metadata.tables):
        model_cols = {c.name for c in Base.metadata.tables[table].columns}
        if table not in db_tables:
            problems.append(f"MISSING TABLE: {table}")
            continue
        missing = model_cols - db_tables[table]
        extra = db_tables[table] - model_cols
        if missing:
            problems.append(f"MISSING COLUMNS in {table}: {sorted(missing)}")
        if extra:
            print(f"  note: {table} has extra (legacy) columns: {sorted(extra)}")

    print()
    if problems:
        print(f"SCHEMA DRIFT: {len(problems)} problem(s)")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("SCHEMA OK: DB matches models exactly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
