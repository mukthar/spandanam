"""Which story an article belongs to, for grouping across publishers.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: str | Sequence[str] | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('articles', sa.Column('story_id', sa.Uuid(), nullable=True))
    op.create_index('ix_articles_story_id', 'articles', ['story_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_articles_story_id', table_name='articles')
    op.drop_column('articles', 'story_id')
