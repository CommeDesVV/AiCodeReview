"""add users table and user_id to review_sessions

Revision ID: f30ffa068561
Revises: 8a2b1c3d4e5f
Create Date: 2026-06-12 14:08:01.059897

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f30ffa068561'
down_revision: Union[str, Sequence[str], None] = '8a2b1c3d4e5f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE TABLE IF NOT EXISTS users (id VARCHAR NOT NULL, username VARCHAR(64) NOT NULL, hashed_password VARCHAR(128) NOT NULL, role VARCHAR(16), created_at DATETIME, PRIMARY KEY (id), UNIQUE (username))")
    try:
        op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username)")
    except Exception:
        pass  # SQLite < 3.35 doesn't support IF NOT EXISTS; index may already exist

    with op.batch_alter_table('review_sessions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.String(), nullable=True))
        batch_op.create_foreign_key('fk_review_sessions_user_id', 'users', ['user_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('review_sessions', schema=None) as batch_op:
        batch_op.drop_constraint('fk_review_sessions_user_id', type_='foreignkey')
        batch_op.drop_column('user_id')

    op.drop_table('users')
