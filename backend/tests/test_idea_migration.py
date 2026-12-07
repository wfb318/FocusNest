import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


def test_idea_migration_preserves_existing_data_and_protects_saved_ideas():
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    users = sa.Table("users", metadata, sa.Column("id", sa.String(36), primary_key=True))
    metadata.create_all(engine)
    path = Path(__file__).resolve().parents[1] / "alembic/versions/0020_ideas.py"
    spec = importlib.util.spec_from_file_location("idea_migration_test", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    try:
        with engine.begin() as connection:
            connection.execute(users.insert().values(id="existing-user"))
            migration.op = Operations(MigrationContext.configure(connection))
            migration.upgrade()
            assert connection.scalar(sa.text("SELECT COUNT(*) FROM users")) == 1
            assert connection.scalar(sa.text("SELECT COUNT(*) FROM ideas")) == 0
            connection.execute(
                sa.text(
                    "INSERT INTO ideas (id,user_id,content,revision,created_at,updated_at) "
                    "VALUES ('idea','existing-user','preserved idea','revision',"
                    "CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
                )
            )
            with pytest.raises(RuntimeError, match="Back up"):
                migration.downgrade()
            assert connection.scalar(sa.text("SELECT COUNT(*) FROM ideas")) == 1
            connection.execute(sa.text("DELETE FROM ideas"))
            migration.downgrade()
            assert "ideas" not in sa.inspect(connection).get_table_names()
            assert connection.scalar(sa.text("SELECT COUNT(*) FROM users")) == 1
    finally:
        engine.dispose()
