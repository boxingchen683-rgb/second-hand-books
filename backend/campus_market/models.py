"""Relational models. Service modules own state transitions and transactions."""
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import (String, Text, Integer, DateTime, Numeric, ForeignKey, JSON,
                        UniqueConstraint, CheckConstraint, Index)
from sqlalchemy.dialects.mysql import DATETIME
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Recommendation cutoffs compare precise UTC instants, including immediately after publishing.
activity_time = DateTime().with_variant(DATETIME(fsp=6), 'mysql')
RETAIL_REFERENCE_STATUS = 'reference'


class Base(DeclarativeBase):
    pass


class Setting(Base):
    __tablename__ = 'app_settings'
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


class Entity:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Campus(Entity, Base):
    __tablename__ = 'campuses'
    name: Mapped[str] = mapped_column(String(60), unique=True)


class Category(Entity, Base):
    __tablename__ = 'categories'
    name: Mapped[str] = mapped_column(String(40), unique=True)


class User(Entity, Base):
    __tablename__ = 'users'
    username: Mapped[str] = mapped_column(String(40), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    nickname: Mapped[str] = mapped_column(String(40))
    role: Mapped[str] = mapped_column(String(16), default='student')
    status: Mapped[str] = mapped_column(String(16), default='active')
    campus_id: Mapped[int | None] = mapped_column(ForeignKey('campuses.id'))
    interests: Mapped[list] = mapped_column(JSON, default=list)
    bio: Mapped[str] = mapped_column(String(300), default='')


class AuthSession(Base):
    __tablename__ = 'auth_sessions'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class Item(Entity, Base):
    __tablename__ = 'items'
    created_at: Mapped[datetime] = mapped_column(activity_time, default=now)
    seller_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey('categories.id'))
    campus_id: Mapped[int] = mapped_column(ForeignKey('campuses.id'))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    specifications: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    condition: Mapped[str] = mapped_column(String(20))
    meetup_location: Mapped[str] = mapped_column(String(120))
    audit_status: Mapped[str] = mapped_column(String(20), default='draft')
    trade_status: Mapped[str] = mapped_column(String(20), default='available')
    audit_reason: Mapped[str] = mapped_column(String(500), default='')
    # No cyclic FK; consistency is owned by trade service within one transaction.
    active_order_id: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    __table_args__ = (CheckConstraint('price > 0', name='ck_item_price'),
        Index('ix_items_public', 'audit_status', 'trade_status', 'category_id', 'created_at'))


class ImageAsset(Entity, Base):
    __tablename__ = 'image_assets'
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    item_id: Mapped[int | None] = mapped_column(ForeignKey('items.id'), index=True)
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)
    position: Mapped[int] = mapped_column(Integer, default=0)


class ItemLog(Entity, Base):
    __tablename__ = 'item_logs'
    created_at: Mapped[datetime] = mapped_column(activity_time, default=now)
    item_id: Mapped[int] = mapped_column(ForeignKey('items.id'), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    audit_status: Mapped[str] = mapped_column(String(20))
    trade_status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(500))
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)


class Order(Entity, Base):
    __tablename__ = 'orders'
    item_id: Mapped[int] = mapped_column(ForeignKey('items.id'), index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    title_snapshot: Mapped[str] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default='pending')
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    meetup_at: Mapped[datetime] = mapped_column(DateTime)
    meetup_location: Mapped[str] = mapped_column(String(120))
    buyer_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    seller_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)
    cancel_requested_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    idempotency_key: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint('buyer_id', 'idempotency_key', name='uq_order_request'),
        CheckConstraint('buyer_id <> seller_id', name='ck_order_parties'))


class OrderLog(Entity, Base):
    __tablename__ = 'order_logs'
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    action: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(500), default='')


class Favorite(Entity, Base):
    __tablename__ = 'favorites'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey('items.id'))
    __table_args__ = (UniqueConstraint('user_id', 'item_id', name='uq_favorite'),)


class Review(Entity, Base):
    __tablename__ = 'reviews'
    order_id: Mapped[int] = mapped_column(ForeignKey('orders.id'))
    reviewer_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    reviewee_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(String(500))
    visible: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (UniqueConstraint('order_id', 'reviewer_id', name='uq_review'),
        CheckConstraint('rating BETWEEN 1 AND 5', name='ck_review_rating'))


class Conversation(Entity, Base):
    __tablename__ = 'conversations'
    item_id: Mapped[int] = mapped_column(ForeignKey('items.id'))
    buyer_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    seller_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    __table_args__ = (UniqueConstraint('item_id', 'buyer_id', name='uq_conversation'),)


class Message(Entity, Base):
    __tablename__ = 'messages'
    conversation_id: Mapped[int] = mapped_column(ForeignKey('conversations.id'), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    content: Mapped[str] = mapped_column(String(2000))
    read_at: Mapped[datetime | None] = mapped_column(DateTime)


class Report(Entity, Base):
    __tablename__ = 'reports'
    reporter_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    target_type: Mapped[str] = mapped_column(String(20))
    target_id: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(20), default='open')
    result: Mapped[str] = mapped_column(String(1000), default='')
    handler_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'))


class Announcement(Entity, Base):
    __tablename__ = 'announcements'
    title: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(Text)
    published: Mapped[bool] = mapped_column(default=True)
    author_id: Mapped[int] = mapped_column(ForeignKey('users.id'))


class UserEvent(Entity, Base):
    __tablename__ = 'user_events'
    created_at: Mapped[datetime] = mapped_column(activity_time, default=now)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    item_id: Mapped[int] = mapped_column(ForeignKey('items.id'))
    event_type: Mapped[str] = mapped_column(String(20))
    event_key: Mapped[str] = mapped_column(String(120), unique=True)
    __table_args__ = (Index('ix_events_user_time', 'user_id', 'created_at'),)


class Notification(Entity, Base):
    __tablename__ = 'notifications'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    content: Mapped[str] = mapped_column(String(1200))
    link: Mapped[str] = mapped_column(String(150), default='')
    read_at: Mapped[datetime | None] = mapped_column(DateTime)


class AdminLog(Entity, Base):
    __tablename__ = 'admin_logs'
    admin_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    action: Mapped[str] = mapped_column(String(60))
    target_id: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(1000))


class RecommendationLog(Entity, Base):
    __tablename__ = 'recommendation_logs'
    user_id: Mapped[int | None] = mapped_column(ForeignKey('users.id'))
    strategy: Mapped[str] = mapped_column(String(30))
    model_version: Mapped[str] = mapped_column(String(64))
    results: Mapped[list] = mapped_column(JSON)
