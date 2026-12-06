import os
import shutil
from uuid import uuid4
from pathlib import Path
from threading import Lock
import joblib
from sqlalchemy import select
from .engine import HybridRecommender
from ..models import Item, UserEvent, now

_models, _lock = {}, Lock()


def item_record(item):
    return {key: getattr(item, key) for key in ('id', 'seller_id', 'title', 'description', 'category_id', 'created_at')}


def event_records(db, before=None):
    stmt = select(UserEvent)
    if before:
        stmt = stmt.where(UserEvent.created_at < before)
    return [{key: getattr(e, key) for key in ('user_id', 'item_id', 'event_type', 'event_key', 'created_at')}
        for e in db.scalars(stmt.order_by(UserEvent.created_at, UserEvent.id))]


def train(db, folder):
    cutoff = now()
    items = db.scalars(select(Item).where(Item.audit_status == 'approved', Item.created_at < cutoff).order_by(Item.id)).all()
    model = HybridRecommender().fit([item_record(x) for x in items], event_records(db, cutoff), cutoff)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder/f'model-{uuid4().hex}.tmp'
    try:
        joblib.dump(model, temporary)
        restored = joblib.load(temporary)
        if not isinstance(restored, HybridRecommender):
            raise ValueError('模型验证未通过')
        primary = folder/'model.joblib'
        if primary.exists():
            try:
                previous = joblib.load(primary)
            except Exception:
                previous = None
            if isinstance(previous, HybridRecommender):
                backup = folder/f'previous-{uuid4().hex}.tmp'
                try:
                    shutil.copyfile(primary, backup)
                    os.replace(backup, folder/'model.previous.joblib')
                finally:
                    backup.unlink(missing_ok=True)
        os.replace(temporary, primary)
    finally:
        temporary.unlink(missing_ok=True)
    return {'version': model.version, 'items': len(items), 'feedback_pairs': len(model.feedback)}


def load(folder):
    # Only a server-owned path is accepted. Uploaded files are never deserialized.
    with _lock:
        for name in ('model.joblib', 'model.previous.joblib'):
            path = Path(folder)/name
            try:
                key = (str(path.resolve()), path.stat().st_mtime_ns)
                if key in _models:
                    return _models[key]
                model = joblib.load(path)
                if not isinstance(model, HybridRecommender):
                    continue
                _models.clear()
                _models[key] = model
                return model
            except Exception:
                continue
    return None
