"""The link to each article's picture, for the news cards.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: str | Sequence[str] | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('articles', sa.Column('image_url', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('articles', 'image_url')
