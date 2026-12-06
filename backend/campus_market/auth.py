import hashlib
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta
from threading import Lock
from flask import Blueprint, current_app, g, request, jsonify
from sqlalchemy import select, delete
from werkzeug.security import generate_password_hash, check_password_hash
from .models import User, AuthSession, Campus, Category, now
from .common import ApiError, body, text, require_user, integer, get_or_404

bp = Blueprint('auth', __name__)
_attempts, _guard = defaultdict(deque), Lock()


def public_user(user):
    return dict(id=user.id, username=user.username, nickname=user.nickname, role=user.role,
        status=user.status, campus_id=user.campus_id, interests=user.interests, bio=user.bio)


def throttle():
    if current_app.testing:
        return
    key = request.remote_addr or 'unknown'
    with _guard:
        cutoff = time.monotonic()-60
        for address in list(_attempts):
            while _attempts[address] and _attempts[address][0] < cutoff:
                _attempts[address].popleft()
            if not _attempts[address]:
                del _attempts[address]
        bucket = _attempts[key]
        if len(bucket) >= 20:
            raise ApiError('尝试过于频繁，请一分钟后重试', 429, 'rate_limited')
        bucket.append(time.monotonic())


def password(data, key='password'):
    value = data.get(key)
    if not isinstance(value, str) or not 10 <= len(value) <= 128:
        raise ApiError('密码需为10至128个字符')
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ApiError('密码需要同时包含字母和数字')
    return value


def login_response(user):
    if g.auth_session:
        g.db.delete(g.auth_session)
    token, csrf = secrets.token_urlsafe(32), secrets.token_hex(32)
    g.db.add(AuthSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user.id,
        csrf_token=csrf, expires_at=now()+timedelta(hours=current_app.config['SESSION_HOURS'])))
    response = jsonify(data={'user': public_user(user), 'csrf_token': csrf})
    response.set_cookie('campus_session', token, httponly=True, samesite='Lax',
        secure=current_app.config['COOKIE_SECURE'], max_age=current_app.config['SESSION_HOURS']*3600, path='/')
    return response


@bp.post('/auth/register')
def register():
    throttle()
    data = body()
    username = text(data, 'username', 3, 40).lower()
    if not re.fullmatch(r'[a-z0-9_]{3,40}', username):
        raise ApiError('账号仅支持小写英文字母、数字和下划线')
    if g.db.scalar(select(User.id).where(User.username == username)):
        raise ApiError('该账号已注册', 409, 'username_taken')
    campus = get_or_404(Campus, integer(data.get('campus_id')))
    user = User(username=username, nickname=text(data, 'nickname', 1, 40), campus_id=campus.id,
        password_hash=generate_password_hash(password(data)), role='student')
    g.db.add(user)
    g.db.flush()
    return login_response(user)


@bp.post('/auth/login')
def login():
    throttle()
    data = body()
    user = g.db.scalar(select(User).where(User.username == text(data, 'username', 1, 40).lower()))
    supplied = data.get('password', '')
    if not isinstance(supplied, str) or len(supplied) > 128 or not user or not check_password_hash(user.password_hash, supplied):
        raise ApiError('账号或密码不正确', 401, 'login_failed')
    if user.status != 'active':
        raise ApiError('账号已停用，请联系管理员', 403, 'account_disabled')
    return login_response(user)


@bp.get('/auth/session')
def session_info():
    return {'data': {'user': public_user(g.user) if g.user else None,
        'csrf_token': g.auth_session.csrf_token if g.auth_session else None}}


@bp.post('/auth/logout')
def logout():
    if g.auth_session:
        g.db.delete(g.auth_session)
    response = jsonify(data={'message': '已退出登录'})
    response.delete_cookie('campus_session', path='/')
    return response


@bp.patch('/me')
@require_user
def update_profile():
    data = body()
    if 'nickname' in data:
        g.user.nickname = text(data, 'nickname', 1, 40)
    if 'bio' in data:
        g.user.bio = text(data, 'bio', 0, 300)
    if 'campus_id' in data:
        g.user.campus_id = get_or_404(Campus, integer(data['campus_id'])).id
    if 'interests' in data:
        if not isinstance(data['interests'], list) or len(data['interests']) > 10:
            raise ApiError('最多选择10个兴趣分类')
        ids = sorted(set(integer(x) for x in data['interests']))
        for identifier in ids:
            get_or_404(Category, identifier)
        g.user.interests = ids
    return {'data': public_user(g.user)}


@bp.post('/me/password')
@require_user
def change_password():
    data = body()
    old = data.get('current_password', '')
    if not isinstance(old, str) or not check_password_hash(g.user.password_hash, old):
        raise ApiError('原密码不正确')
    g.user.password_hash = generate_password_hash(password(data, 'new_password'))
    g.db.execute(delete(AuthSession).where(AuthSession.user_id == g.user.id))
    response = jsonify(data={'message': '密码已更新，请重新登录'})
    response.delete_cookie('campus_session', path='/')
    return response
