"""Keep the full report result and item audit reason in user notifications."""
from alembic import op
import sqlalchemy as sa

revision = '0002_notification_length'
down_revision = '0001_initial'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('notifications') as batch:
        batch.alter_column('content', existing_type=sa.String(500),
                           type_=sa.String(1200), existing_nullable=False)


def downgrade():
    with op.batch_alter_table('notifications') as batch:
        batch.alter_column('content', existing_type=sa.String(1200),
                           type_=sa.String(500), existing_nullable=False)
