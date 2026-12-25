"""News sources, articles, ingestion runs and logs, admin users (SP-008, SP-009).
Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25 05:39:50.075203
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '0002'
down_revision: str | Sequence[str] | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('admin_users',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('password_hash', sa.Text(), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_admin_users')),
    sa.UniqueConstraint('email', name=op.f('uq_admin_users_email'))
    )
    op.create_table('ingestion_runs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('articles_found', sa.Integer(), server_default='0', nullable=False),
    sa.Column('articles_inserted', sa.Integer(), server_default='0', nullable=False),
    sa.Column('duplicates_skipped', sa.Integer(), server_default='0', nullable=False),
    sa.Column('error_count', sa.Integer(), server_default='0', nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ingestion_runs'))
    )
    op.create_index('ix_ingestion_runs_started_at', 'ingestion_runs', [sa.literal_column('started_at DESC')], unique=False)
    op.create_table('news_sources',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('code', sa.String(length=80), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('feed_url', sa.Text(), nullable=False),
    sa.Column('website_url', sa.Text(), nullable=True),
    sa.Column('language', sa.String(length=10), nullable=True),
    sa.Column('is_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('last_attempt_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_success_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_news_sources')),
    sa.UniqueConstraint('code', name=op.f('uq_news_sources_code'))
    )
    op.create_table('articles',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('original_url', sa.Text(), nullable=False),
    sa.Column('normalized_url', sa.Text(), nullable=False),
    sa.Column('language', sa.String(length=10), nullable=True),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('collected_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['source_id'], ['news_sources.id'], name=op.f('fk_articles_source_id_news_sources')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_articles')),
    sa.UniqueConstraint('source_id', 'normalized_url', name='uq_articles_source_id_normalized_url')
    )
    op.create_index('ix_articles_collected_at', 'articles', [sa.literal_column('collected_at DESC')], unique=False)
    op.create_index('ix_articles_published_at', 'articles', [sa.literal_column('published_at DESC')], unique=False)
    op.create_index('ix_articles_source_id', 'articles', ['source_id'], unique=False)
    op.create_table('ingestion_source_logs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('run_id', sa.Uuid(), nullable=False),
    sa.Column('source_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('articles_found', sa.Integer(), server_default='0', nullable=False),
    sa.Column('articles_inserted', sa.Integer(), server_default='0', nullable=False),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('attempted_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['run_id'], ['ingestion_runs.id'], name=op.f('fk_ingestion_source_logs_run_id_ingestion_runs')),
    sa.ForeignKeyConstraint(['source_id'], ['news_sources.id'], name=op.f('fk_ingestion_source_logs_source_id_news_sources')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ingestion_source_logs'))
    )
    op.create_index('ix_ingestion_source_logs_attempted_at', 'ingestion_source_logs', [sa.literal_column('attempted_at DESC')], unique=False)
    op.create_index(op.f('ix_ingestion_source_logs_run_id'), 'ingestion_source_logs', ['run_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_ingestion_source_logs_run_id'), table_name='ingestion_source_logs')
    op.drop_index('ix_ingestion_source_logs_attempted_at', table_name='ingestion_source_logs')
    op.drop_table('ingestion_source_logs')
    op.drop_index('ix_articles_source_id', table_name='articles')
    op.drop_index('ix_articles_published_at', table_name='articles')
    op.drop_index('ix_articles_collected_at', table_name='articles')
    op.drop_table('articles')
    op.drop_table('news_sources')
    op.drop_index('ix_ingestion_runs_started_at', table_name='ingestion_runs')
    op.drop_table('ingestion_runs')
    op.drop_table('admin_users')
