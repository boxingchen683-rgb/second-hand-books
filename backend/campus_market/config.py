from pathlib import Path
import os
from dotenv import load_dotenv
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[2]


def configuration():
    load_dotenv(ROOT / '.env', override=False)
    secret = os.getenv('SECRET_KEY', '')
    if len(secret) < 32 or secret.startswith('replace-'):
        raise RuntimeError('请先在本地 .env 中设置至少32位随机 SECRET_KEY。')
    # URL.create escapes special characters in passwords without printing them.
    database = URL.create('mysql+pymysql', username=os.getenv('DB_USER', ''),
        password=os.getenv('DB_PASSWORD', ''), host=os.getenv('DB_HOST', '127.0.0.1'),
        port=int(os.getenv('DB_PORT', '3306')), database=os.getenv('DB_NAME', 'campus_market'),
        query={'charset': 'utf8mb4'})
    return dict(SECRET_KEY=secret, DATABASE_URL=database, MAX_CONTENT_LENGTH=8*1024*1024,
        UPLOAD_DIR=ROOT/'instance'/'uploads', MODEL_DIR=ROOT/'instance'/'models',
        SESSION_HOURS=int(os.getenv('SESSION_HOURS', 24)),
        ORDER_EXPIRY_HOURS=int(os.getenv('ORDER_EXPIRY_HOURS', 24)),
        RECOMMENDATION_EXPOSURES=os.getenv('RECOMMENDATION_EXPOSURES', 'false').lower() == 'true',
        COOKIE_SECURE=os.getenv('COOKIE_SECURE', 'false').lower() == 'true',
        ALLOWED_ORIGINS={f'http://{host}:{os.getenv("FRONTEND_PORT", "5173")}'
            for host in ('127.0.0.1', 'localhost')},
        TESTING=False)
