"""SQLAlchemy engine / session factory / base class."""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    url = settings.contextforge_database_url
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        # Ensure the file's directory exists (fresh clones have no data/runtime/).
        db_path = url.replace("sqlite:///", "", 1)
        if db_path and db_path != ":memory:":
            from pathlib import Path

            Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    """FastAPI dependency providing a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables if they do not exist (dev bootstrap; Alembic owns migrations)."""
    from app import models  # noqa: F401  (register mappings)

    Base.metadata.create_all(bind=engine)
