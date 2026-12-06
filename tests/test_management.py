from sqlalchemy import URL, delete
from manage import server_url
from campus_market.admin_bootstrap import create_administrator, has_administrator
from campus_market.models import User
from werkzeug.security import check_password_hash
import pytest


def test_new_database_can_be_created_from_server_connection():
    project_url = URL.create('mysql+pymysql', username='example', password='not-a-real-password@',
        host='127.0.0.1', port=3306, database='new_campus_database',
        query={'charset': 'utf8mb4'})
    result = server_url(project_url)
    assert result.database is None
    assert result.username == project_url.username
    assert result.password == project_url.password
    assert result.host == project_url.host
    assert result.query == project_url.query


def test_first_run_creates_only_one_administrator_with_hashed_password(app):
    with app.extensions['session_factory']() as db:
        db.execute(delete(User).where(User.role == 'admin'))
        db.commit()
        assert has_administrator(db) is False
        account = create_administrator(db, 'site_admin', 'ExamplePassword123!', first_only=True)
        db.commit()
        assert account.role == 'admin'
        assert account.password_hash != 'ExamplePassword123!'
        assert check_password_hash(account.password_hash, 'ExamplePassword123!')
        assert has_administrator(db) is True
        with pytest.raises(ValueError, match='已经存在'):
            create_administrator(db, 'second_admin', 'ExamplePassword123!', first_only=True)


def test_administrator_requires_strong_password(app):
    with app.extensions['session_factory']() as db:
        with pytest.raises(ValueError, match='密码'):
            create_administrator(db, 'new_admin', 'short')
