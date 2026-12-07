"""Store optional book editions, ISBNs and electronics model numbers."""
from alembic import op
import sqlalchemy as sa


revision = '0004_item_specifications'
down_revision = '0003_activity_time_precision'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('items', sa.Column('specifications', sa.JSON(), nullable=True))


def downgrade():
    if op.get_bind().scalar(sa.text('SELECT 1 FROM items WHERE specifications IS NOT NULL LIMIT 1')):
        raise RuntimeError('已有商品规格，回退应用时请保留该字段。')
    op.drop_column('items', 'specifications')
