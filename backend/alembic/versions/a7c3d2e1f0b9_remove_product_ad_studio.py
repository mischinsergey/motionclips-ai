"""remove product ad studio

Product Ad Studio (товары, факты, брифы, концепции, storyboard, рекламный рендер)
убран из продукта: платформа сосредоточена на монтаже клипов из длинного видео.

Revision ID: a7c3d2e1f0b9
Revises: 20091d1c0374
Create Date: 2026-12-09 18:30:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'a7c3d2e1f0b9'
down_revision: str | None = '20091d1c0374'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_AD_TABLES = (
    'storyboard_scenes',
    'storyboards',
    'ad_concepts',
    'ad_briefs',
    'product_claims',
    'product_attributes',
    'products',
)


def upgrade() -> None:
    # Рекламные ролики и пустые рекламные проекты больше нечем открыть.
    op.execute(sa.text("DELETE FROM export_assets WHERE project_id IS NULL"))
    op.execute(sa.text("DELETE FROM projects WHERE workflow_type = 'product_ads'"))

    with op.batch_alter_table('export_assets', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_export_assets_product_id'))
        batch_op.drop_index(batch_op.f('ix_export_assets_ad_concept_id'))
        batch_op.drop_column('ad_concept_id')
        batch_op.drop_column('product_id')

    with op.batch_alter_table('analytics_events', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_analytics_events_product_id'))
        batch_op.drop_column('product_id')

    for table in _AD_TABLES:
        op.drop_table(table)


def downgrade() -> None:
    raise NotImplementedError(
        "Product Ad Studio was removed; restore it from git history if it is ever needed."
    )
