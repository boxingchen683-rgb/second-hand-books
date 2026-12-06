"""Local administrator creation shared by CLI and first-run setup."""
import re

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from .models import User


def has_administrator(db):
    return db.scalar(select(User.id).where(User.role == 'admin').limit(1)) is not None


def create_administrator(db, username, password, *, first_only=False):
    if not isinstance(username, str) or not re.fullmatch(r'[a-z0-9_]{3,40}', username):
        raise ValueError('账号应为3至40位小写英文、数字或下划线')
    if (not isinstance(password, str) or not 10 <= len(password) <= 128
            or not any(c.isalpha() for c in password)
            or not any(c.isdigit() for c in password)):
        raise ValueError('密码应为10至128位，包含字母和数字')
    if first_only and has_administrator(db):
        raise ValueError('网站管理员已经存在，请直接登录')
    if db.scalar(select(User.id).where(User.username == username).limit(1)):
        raise ValueError('账号已存在，请换一个账号名')
    administrator = User(username=username, nickname='校园管理员', role='admin',
        password_hash=generate_password_hash(password))
    db.add(administrator)
    db.flush()
    return administrator
