"""user referrals

Программа «Пригласи друга»: код пользователя и ссылка на пригласившего.

Revision ID: d2f6a9b4c8e1
Revises: c4e8f1a2b3d5
Create Date: 2026-12-09 22:30:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'd2f6a9b4c8e1'
down_revision: str | None = 'c4e8f1a2b3d5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('referral_code', sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column('referred_by_id', sa.String(length=36), nullable=True))
        batch_op.create_index('ix_users_referral_code', ['referral_code'], unique=True)
        batch_op.create_index('ix_users_referred_by_id', ['referred_by_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index('ix_users_referred_by_id')
        batch_op.drop_index('ix_users_referral_code')
        batch_op.drop_column('referred_by_id')
        batch_op.drop_column('referral_code')
