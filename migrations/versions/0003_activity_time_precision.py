"""Preserve UTC subsecond ordering for recommendation history in MySQL."""

from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects import mysql


revision = '0003_activity_time_precision'
down_revision = '0002_notification_length'
branch_labels = None
depends_on = None
TABLES = ('items', 'item_logs', 'user_events')


def upgrade():
    if op.get_context().dialect.name == 'mysql':
        for table in TABLES:
            op.alter_column(table, 'created_at', existing_type=mysql.DATETIME(),
                            type_=mysql.DATETIME(fsp=6), existing_nullable=False)


def downgrade():
    if op.get_context().dialect.name == 'mysql':
        connection = op.get_bind()
        if any(connection.scalar(text(f'SELECT 1 FROM {table} WHERE MICROSECOND(created_at) <> 0 LIMIT 1'))
               for table in TABLES):
            raise RuntimeError('已有微秒记录，降级字段会损失历史时间精度。')
        for table in TABLES:
            op.alter_column(table, 'created_at', existing_type=mysql.DATETIME(fsp=6),
                            type_=mysql.DATETIME(), existing_nullable=False)
