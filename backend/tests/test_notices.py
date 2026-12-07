import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from test_auth import bearer, login, registration
from test_auth import context as context

from app.models.user import User
from app.services.notices import NOTICE_VERSION


def test_new_user_acknowledgement_is_persistent_idempotent_and_account_scoped(context):
    client, connection = context
    first, first_user = registration(client)
    second, second_user = registration(client)
    assert first_user["notice_seen_version"] is None
    headers = bearer(login(client, first))
    for _ in range(2):
        result = client.post(
            "/api/v1/users/me/notice/read", headers=headers, json={"version": NOTICE_VERSION}
        )
        assert result.status_code == 200
        assert result.json()["data"]["notice_seen_version"] == NOTICE_VERSION
    # Login/refresh on another device reads the database, not a browser-local seen marker.
    assert login(client, first).json()["data"]["user"]["notice_seen_version"] == NOTICE_VERSION
    assert connection.scalar(
        sa.select(User.notice_seen_version).where(User.id == second_user["id"])
    ) is None
    assert login(client, second).json()["data"]["user"]["notice_seen_version"] is None


def test_unauthenticated_forged_or_stale_acknowledgements_are_rejected(context):
    client, connection = context
    url = "/api/v1/users/me/notice/read"
    assert client.post(url, json={"version": NOTICE_VERSION}).status_code == 401
    first, user = registration(client)
    headers = bearer(login(client, first))
    assert client.post(url, headers=headers, json={"version": "future-version"}).status_code == 409
    assert client.post(
        url, headers=headers, json={"version": NOTICE_VERSION, "user_id": "another-account"}
    ).status_code == 422
    assert client.patch(
        "/api/v1/users/me", headers=headers, json={"notice_seen_version": NOTICE_VERSION}
    ).status_code == 422
    assert connection.scalar(
        sa.select(User.notice_seen_version).where(User.id == user["id"])
    ) is None


def test_migration_preserves_old_users_and_only_new_users_receive_welcome():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT)"))
        connection.execute(sa.text("INSERT INTO users VALUES ('old', 'UnchangedName')"))
        path = Path(__file__).resolve().parents[1] / "alembic/versions/0022_welcome_notice.py"
        spec = importlib.util.spec_from_file_location("notice_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.op = Operations(MigrationContext.configure(connection))
        migration.upgrade()
        existing = connection.execute(
            sa.text("SELECT username,notice_seen_version FROM users")
        ).one()
        assert existing == (
            "UnchangedName", "2026-12-07.1"
        )
        connection.execute(sa.text("INSERT INTO users(id,username) VALUES ('new', 'NewUser')"))
        assert connection.scalar(
            sa.text("SELECT notice_seen_version FROM users WHERE id='new'")
        ) is None
        migration.downgrade()
        assert connection.scalar(sa.text("SELECT COUNT(*) FROM users")) == 2
    engine.dispose()
