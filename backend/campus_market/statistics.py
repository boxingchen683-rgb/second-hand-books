"""Count completed orders by campus calendar days while retaining UTC storage."""
from datetime import datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, literal_column, select

from .models import Order, now


CAMPUS_OFFSET = timedelta(hours=8)


def completed_order_period(db, days):
    today = (now() + CAMPUS_OFFSET).date()
    first = today - timedelta(days=days - 1)
    start = datetime.combine(first, time.min) - CAMPUS_OFFSET
    stop = datetime.combine(today + timedelta(days=1), time.min) - CAMPUS_OFFSET
    if db.get_bind().dialect.name == 'mysql':
        local_day = func.date(func.timestampadd(literal_column('HOUR'), 8, Order.completed_at))
    else:
        local_day = func.date(Order.completed_at, '+8 hours')
    rows = db.execute(select(local_day, func.count(), func.sum(Order.amount)).where(
        Order.status == 'completed', Order.completed_at >= start, Order.completed_at < stop,
    ).group_by(local_day).order_by(local_day)).all()
    return {
        'period': {'days': days, 'start': first.isoformat(), 'end': today.isoformat(),
                   'timezone': 'Asia/Shanghai', 'count': sum(count for _, count, _ in rows),
                   'amount': format(sum((amount for _, _, amount in rows), Decimal(0)), '.2f')},
        'trend': [{'date': str(day), 'count': count, 'amount': format(amount, '.2f')}
                  for day, count, amount in rows],
    }
