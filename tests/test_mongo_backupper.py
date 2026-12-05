import gzip
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import CompositeWaitStrategy, ExecWaitStrategy, LogMessageWaitStrategy

from docker_backupper.backuppers.databases import Mongo
from tests.conftest import AppFactory, container_name, run_in_container

IMAGE = "mongo:9.0.4"
USERNAME = "root"
PASSWORD = "secret"


@pytest.fixture(scope="module")
def mongo_container() -> Iterator[DockerContainer]:
    shell = f"mongosh --quiet --username {USERNAME} --password {PASSWORD} --authenticationDatabase admin"
    container = (
        DockerContainer(IMAGE)
        .with_name(container_name("mongo"))
        .with_env("MONGO_INITDB_ROOT_USERNAME", USERNAME)
        .with_env("MONGO_INITDB_ROOT_PASSWORD", PASSWORD)
        .waiting_for(
            CompositeWaitStrategy(
                # the root user is created against a first server that the entrypoint then replaces
                LogMessageWaitStrategy("MongoDB init process complete"),
                ExecWaitStrategy(["sh", "-c", f'{shell} --eval "db.adminCommand({{ping: 1}})"']),
            )
        )
    )
    container.start()

    try:
        run_in_container(container, f"{shell} shop --eval \"db.orders.insertOne({{note: 'first order'}})\"")

        yield container
    finally:
        container.stop()


def test_backup_writes_an_archive_holding_the_seeded_document(
    make_app: AppFactory,
    mongo_container: DockerContainer,
    storage_path: str,
) -> None:
    app = make_app(
        {
            "container_types": {"mongo": {"storage_path": storage_path}},
            "containers": [
                {
                    "name": mongo_container.get_wrapped_container().name,
                    "type": "mongo",
                    "config": {"username": USERNAME, "password": PASSWORD},
                }
            ],
        }
    )

    assert Mongo(app).backup()

    archives = sorted(Path(storage_path).rglob("*_shop.gz.bin"))

    assert len(archives) == 1
    assert b"first order" in gzip.decompress(archives[0].read_bytes())
