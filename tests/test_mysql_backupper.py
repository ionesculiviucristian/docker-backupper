import gzip
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import ExecWaitStrategy

from docker_backupper.backuppers.databases import MySQL
from tests.conftest import AppFactory, container_name, run_in_container

IMAGE = "mysql:8.0.44"
USERNAME = "root"
PASSWORD = "secret"
SEED_DATABASE = (
    "CREATE DATABASE shop; "
    "CREATE TABLE shop.orders (id int, note varchar(32)); "
    "INSERT INTO shop.orders VALUES (1, 'first order')"
)


@pytest.fixture(scope="module")
def mysql_container() -> Iterator[DockerContainer]:
    credentials = f"--user {USERNAME} --password={PASSWORD}"
    # the server of the first start skips networking, so TCP tells it apart from the one that stays
    readiness = f'mysql --protocol=TCP --host=127.0.0.1 {credentials} --execute "SELECT 1"'
    container = (
        DockerContainer(IMAGE)
        .with_name(container_name("mysql"))
        .with_env("MYSQL_ROOT_PASSWORD", PASSWORD)
        .waiting_for(ExecWaitStrategy(["sh", "-c", readiness]))
    )
    container.start()

    try:
        run_in_container(container, f'mysql {credentials} --execute "{SEED_DATABASE}"')

        yield container
    finally:
        container.stop()


def test_backup_writes_a_dump_holding_the_seeded_row(
    make_app: AppFactory,
    mysql_container: DockerContainer,
    storage_path: str,
) -> None:
    app = make_app(
        {
            "container_types": {"mysql": {"storage_path": storage_path}},
            "containers": [
                {
                    "name": mysql_container.get_wrapped_container().name,
                    "type": "mysql",
                    "config": {"username": USERNAME, "password": PASSWORD},
                }
            ],
        }
    )

    assert MySQL(app).backup()

    dumps = sorted(Path(storage_path).rglob("*_shop.sql.gz"))

    assert len(dumps) == 1

    dump = gzip.decompress(dumps[0].read_bytes()).decode()

    assert "`orders`" in dump
    assert "first order" in dump
