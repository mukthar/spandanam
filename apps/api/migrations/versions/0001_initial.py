"""Initial empty revision: the baseline that M2's tables (SP-008) build on.

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""
from collections.abc import Sequence

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
