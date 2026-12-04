"""Initial core schema (19 domain entities + users + settings)

Revision ID: 0001_initial_core
Revises:
Create Date: 2026-12-04 00:00:00
"""
from alembic import op

from app.core.db import Base
import app.core.models  # noqa: F401


revision = "0001_initial_core"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
