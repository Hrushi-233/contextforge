"""add workspace_id to evaluation_runs (schema drift repair)

Some dev databases were created by an older ``create_all`` and then
``alembic stamp``ed at head, so the initial migration never actually ran and
``evaluation_runs`` is missing its ``workspace_id`` column + index. Fresh
databases created by ``alembic upgrade`` already have both — this migration
inspects the live schema first and only applies what is missing.

Revision ID: f3a91c7d2e58
Revises: 93c3231655bc
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "f3a91c7d2e58"
down_revision = "93c3231655bc"
branch_labels = None
depends_on = None

TABLE = "evaluation_runs"
COLUMN = "workspace_id"
INDEX = "ix_evaluation_runs_workspace_id"


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns(TABLE)}
    if COLUMN not in cols:
        op.add_column(TABLE, sa.Column(COLUMN, sa.Integer(), nullable=True))
    idx = {i["name"] for i in insp.get_indexes(TABLE)}
    if INDEX not in idx:
        op.create_index(INDEX, TABLE, [COLUMN])


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    idx = {i["name"] for i in insp.get_indexes(TABLE)}
    if INDEX in idx:
        op.drop_index(INDEX, table_name=TABLE)
    cols = {c["name"] for c in insp.get_columns(TABLE)}
    if COLUMN in cols:
        op.drop_column(TABLE, COLUMN)
