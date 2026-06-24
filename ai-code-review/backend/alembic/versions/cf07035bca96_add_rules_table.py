"""add rules table

Revision ID: cf07035bca96
Revises: f30ffa068561
Create Date: 2026-06-12 15:04:01.064028

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cf07035bca96'
down_revision: Union[str, Sequence[str], None] = 'f30ffa068561'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create rules table for storing built-in and custom review rules."""
    op.create_table('rules',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('language', sa.String(length=32), nullable=False),
        sa.Column('rule_type', sa.String(length=32), nullable=False),
        sa.Column('severity', sa.String(length=16), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=True, server_default=sa.text("1")),
        sa.Column('source', sa.String(length=16), nullable=True, server_default=sa.text("'custom'")),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    """Drop rules table."""
    op.drop_table('rules')
