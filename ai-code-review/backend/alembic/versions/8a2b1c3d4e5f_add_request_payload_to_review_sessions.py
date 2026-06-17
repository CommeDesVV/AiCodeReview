"""add request_payload to review_sessions

Revision ID: 8a2b1c3d4e5f
Revises: 854ddd807b89
Create Date: 2026-06-05 09:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8a2b1c3d4e5f'
down_revision: Union[str, Sequence[str], None] = '854ddd807b89'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('review_sessions', sa.Column('request_payload', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('review_sessions', 'request_payload')
