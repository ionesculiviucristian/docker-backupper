import tarfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from docker_backupper.backuppers.Docker import docker
from docker_backupper.backuppers.services import RabbitMQ
from tests.conftest import AppFactory, container_name

IMAGE = "rabbitmq:4.4.0-management-alpine"


@pytest.fixture(scope="module")
def rabbitmq_container() -> Iterator[tuple[DockerContainer, str]]:
    volume = docker.client.volumes.create(name=container_name("rabbitmq-data"))
    container = (
        DockerContainer(IMAGE)
        .with_name(container_name("rabbitmq"))
        .with_volume_mapping(volume.name, "/var/lib/rabbitmq", "rw")
        .waiting_for(LogMessageWaitStrategy("Server startup complete"))
    )
    container.start()

    try:
        yield container, volume.name
    finally:
        container.stop()
        volume.remove(force=True)


def test_backup_writes_an_archive_holding_the_volume_data(
    make_app: AppFactory,
    rabbitmq_container: tuple[DockerContainer, str],
    storage_path: str,
) -> None:
    container, volume = rabbitmq_container
    app = make_app(
        {
            "container_types": {"rabbitmq": {"storage_path": storage_path}},
            "containers": [
                {
                    "name": container.get_wrapped_container().name,
                    "type": "rabbitmq",
                    "config": {"volume": volume},
                }
            ],
        }
    )

    assert RabbitMQ(app).backup()

    archives = sorted(Path(storage_path).rglob(f"*_{volume}.tar.gz"))

    assert len(archives) == 1

    with tarfile.open(archives[0]) as archive:
        assert any(name.startswith("data/mnesia") for name in archive.getnames())

    container.reload()

    assert container.status == "running"
