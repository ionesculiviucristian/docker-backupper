import tarfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import ExecWaitStrategy

from docker_backupper.backuppers.databases import Redis
from tests.conftest import AppFactory, container_name, run_in_container

IMAGE = "redis:8-alpine"
PASSWORD = "secret"


@pytest.fixture(scope="module")
def redis_container() -> Iterator[DockerContainer]:
    client = f"redis-cli --no-auth-warning -a {PASSWORD}"
    container = (
        DockerContainer(IMAGE)
        .with_name(container_name("redis"))
        .with_command(f"redis-server --requirepass {PASSWORD}")
        .waiting_for(ExecWaitStrategy(["sh", "-c", f"{client} ping"]))
    )
    container.start()

    try:
        run_in_container(container, f'{client} SET greeting "first order"')

        yield container
    finally:
        container.stop()


def test_backup_writes_an_archive_holding_the_saved_dump(
    make_app: AppFactory,
    redis_container: DockerContainer,
    storage_path: str,
) -> None:
    app = make_app(
        {
            "container_types": {"redis": {"storage_path": storage_path}},
            "containers": [
                {
                    "name": redis_container.get_wrapped_container().name,
                    "type": "redis",
                    "config": {"password": PASSWORD},
                }
            ],
        }
    )

    assert Redis(app).backup()

    archives = sorted(Path(storage_path).rglob("*_data.tar.gz"))

    assert len(archives) == 1

    with tarfile.open(archives[0]) as archive:
        dump = archive.extractfile("dump.rdb")

        assert dump is not None
        assert b"first order" in dump.read()
