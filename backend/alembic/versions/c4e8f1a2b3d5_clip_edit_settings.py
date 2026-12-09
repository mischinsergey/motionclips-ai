"""clip edit settings

Настройки монтажа клипа (вырезка пауз, заминок, зумы), кэш акцентных моментов и итог
последнего плана монтажа.

Revision ID: c4e8f1a2b3d5
Revises: a7c3d2e1f0b9
Create Date: 2026-12-09 19:10:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'c4e8f1a2b3d5'
down_revision: str | None = 'a7c3d2e1f0b9'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('clip_candidates', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('edit_json', sa.JSON(), nullable=False, server_default='{}')
        )


def downgrade() -> None:
    with op.batch_alter_table('clip_candidates', schema=None) as batch_op:
        batch_op.drop_column('edit_json')
