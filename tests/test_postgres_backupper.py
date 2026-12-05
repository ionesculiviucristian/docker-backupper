import gzip
from pathlib import Path

from docker_backupper.backuppers.databases import Postgres
from tests.conftest import AppFactory, PostgresServer


def test_backup_writes_a_dump_holding_the_seeded_row(
    make_app: AppFactory,
    postgres_server: PostgresServer,
    storage_path: str,
) -> None:
    app = make_app(
        {
            "container_types": {"postgres": {"storage_path": storage_path}},
            "containers": [postgres_server.container_config()],
        }
    )

    assert Postgres(app).backup()

    dumps = sorted(Path(storage_path).rglob("*_shop.sql.gz"))

    assert len(dumps) == 1

    dump = gzip.decompress(dumps[0].read_bytes()).decode()

    assert '"orders"' in dump
    assert "first order" in dump


def test_backup_fails_for_a_role_the_database_does_not_know(
    make_app: AppFactory,
    postgres_server: PostgresServer,
    storage_path: str,
) -> None:
    app = make_app(
        {
            "container_types": {"postgres": {"storage_path": storage_path}},
            "containers": [postgres_server.container_config(username="ghost")],
        }
    )

    assert not Postgres(app).backup()
    assert list(Path(storage_path).rglob("*.sql.gz")) == []


def test_backup_fails_when_the_container_is_not_running(make_app: AppFactory, storage_path: str) -> None:
    app = make_app(
        {
            "container_types": {"postgres": {"storage_path": storage_path}},
            "containers": [
                {
                    "name": "backupper-test-missing-postgres",
                    "type": "postgres",
                    "config": {"username": "postgres", "password": "secret"},
                }
            ],
        }
    )

    assert not Postgres(app).backup()


def test_backup_is_disabled_without_a_postgres_container(make_app: AppFactory, storage_path: str) -> None:
    app = make_app({"container_types": {"postgres": {"storage_path": storage_path}}})
    backupper = Postgres(app)

    assert backupper.is_backup_disabled()
    assert backupper.backup()
