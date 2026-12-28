"""Campagnes de marques : fiches tirées des briefs

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-28 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.models.base

revision: str = '0015'
down_revision: str | None = '0014'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'campaigns',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('file_name', sa.String(length=300), nullable=True),
        sa.Column('file_hash', sa.String(length=64), nullable=True),
        sa.Column('brief_json', sa.Text(), nullable=False),
        sa.Column('links_json', sa.Text(), nullable=False),
        sa.Column('logo_path', sa.String(length=500), nullable=True),
        sa.Column('end_card_path', sa.String(length=500), nullable=True),
        sa.Column('cost_usd', sa.Float(), nullable=False),
        sa.Column('created_at', app.models.base.UTCDateTime(), nullable=False),
        sa.Column('updated_at', app.models.base.UTCDateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('extracting', 'draft', 'validated', 'failed')",
            name=op.f('ck_campaigns_campaign_status_valid'),
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_campaigns')),
        sa.UniqueConstraint('file_hash', name=op.f('uq_campaigns_file_hash')),
    )


def downgrade() -> None:
    op.drop_table('campaigns')
