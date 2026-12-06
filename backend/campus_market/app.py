import hashlib
import secrets
from pathlib import Path
from flask import Flask, g, request, jsonify
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError, OperationalError
from werkzeug.exceptions import HTTPException
from .config import configuration
from .common import ApiError
from .models import AuthSession, User, now


def create_app(overrides=None):
    app = Flask(__name__, static_folder=None)
    if overrides and overrides.get('TESTING'):
        app.config.update(SECRET_KEY='test-only-secret-key-for-isolated-tests',
            DATABASE_URL='sqlite://', UPLOAD_DIR=Path('instance/test-uploads'),
            MODEL_DIR=Path('instance/test-models'), SESSION_HOURS=24, ORDER_EXPIRY_HOURS=24,
            COOKIE_SECURE=False, ALLOWED_ORIGINS={'http://localhost:5173'},
            MAX_CONTENT_LENGTH=8*1024*1024)
    else:
        app.config.update(configuration())
    app.config.update(overrides or {})
    engine_options = {'pool_pre_ping': True, 'hide_parameters': True}
    if str(app.config['DATABASE_URL']).startswith('sqlite'):
        engine_options['connect_args'] = {'check_same_thread': False, 'timeout': 15}
    engine = create_engine(app.config['DATABASE_URL'], **engine_options)
    if engine.dialect.name == 'sqlite':
        @event.listens_for(engine, 'connect')
        def sqlite_foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    app.extensions['engine'] = engine
    app.extensions['session_factory'] = sessionmaker(engine, expire_on_commit=False)

    @app.before_request
    def begin_request():
        g.request_id = secrets.token_hex(8)
        g.db = app.extensions['session_factory']()
        g.user, g.auth_session = None, None
        if request.method == 'OPTIONS':
            return '', 204
        if request.path == '/api/v1/health':
            return None
        origin = request.headers.get('Origin')
        if origin and origin not in app.config['ALLOWED_ORIGINS']:
            raise ApiError('请求来源不受信任', 403, 'origin_forbidden')
        token = request.cookies.get('campus_session')
        if token:
            session = g.db.get(AuthSession, hashlib.sha256(token.encode()).hexdigest())
            if session and session.expires_at > now():
                g.auth_session = session
                g.user = g.db.get(User, session.user_id)
        if request.method not in ('GET', 'HEAD', 'OPTIONS') and g.auth_session:
            csrf = request.headers.get('X-CSRF-Token', '')
            if not secrets.compare_digest(csrf, g.auth_session.csrf_token):
                raise ApiError('页面安全凭证失效，请刷新后重试', 403, 'csrf_failed')

    @app.after_request
    def finish_request(response):
        if hasattr(g, 'db'):
            if response.status_code < 400:
                try:
                    g.db.commit()
                except IntegrityError:
                    g.db.rollback()
                    response = jsonify(error={'code': 'conflict', 'message': '记录重复或状态已变化，请刷新重试'}, request_id=g.request_id)
                    response.status_code = 409
                except OperationalError:
                    g.db.rollback()
                    response = jsonify(error={'code': 'database_unavailable', 'message': '数据库暂不可用，请稍后重试'}, request_id=g.request_id)
                    response.status_code = 503
            else:
                g.db.rollback()
        origin = request.headers.get('Origin')
        if origin in app.config['ALLOWED_ORIGINS']:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Credentials'] = 'true'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-CSRF-Token, Idempotency-Key'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PATCH, PUT, DELETE, OPTIONS'
            response.headers['Vary'] = 'Origin'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Request-ID'] = getattr(g, 'request_id', '')
        return response

    @app.teardown_request
    def close_session(_):
        if hasattr(g, 'db'):
            g.db.close()

    @app.errorhandler(ApiError)
    def known_error(error):
        return jsonify(error={'code': error.code, 'message': error.message}, request_id=g.request_id), error.status

    @app.errorhandler(IntegrityError)
    def conflict(_):
        return known_error(ApiError('记录重复或状态已变化，请刷新重试', 409, 'conflict'))

    @app.errorhandler(OperationalError)
    def unavailable(_):
        return known_error(ApiError('MySQL连接不可用，请完成本地配置并初始化数据库', 503, 'database_unavailable'))

    @app.errorhandler(HTTPException)
    def http_error(error):
        message = '上传文件过大' if error.code == 413 else '请求不存在或格式不正确'
        return known_error(ApiError(message, error.code, 'http_error'))

    @app.errorhandler(Exception)
    def unexpected(error):
        if app.testing:
            raise error
        # Never log request bodies, credentials or connection strings.
        app.logger.error('request=%s exception=%s', g.request_id, type(error).__name__)
        return known_error(ApiError('服务暂时无法完成请求，请保留请求编号联系管理员', 500, 'internal_error'))

    @app.get('/api/v1/health')
    def health():
        return {'data': {'service': 'campus-market', 'status': 'running'}}

    from .auth import bp as auth
    from .catalog import bp as catalog
    from .trade import bp as trade
    from .social import bp as social
    from .admin import bp as admin
    from .recommendation.routes import bp as recommendations
    for blueprint in (auth, catalog, trade, social, admin, recommendations):
        app.register_blueprint(blueprint, url_prefix='/api/v1')
    return app
