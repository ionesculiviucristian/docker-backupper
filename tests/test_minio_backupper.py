import tarfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import ExecWaitStrategy

from docker_backupper.backuppers.services import MinIO
from tests.conftest import AppFactory, container_name, run_in_container

IMAGE = "minio/minio:RELEASE.2025-03-12T18-04-18Z-cpuv1"
ACCESS_KEY = "backupper"
SECRET_KEY = "secretsecret"
URL = "http://127.0.0.1:9000"


@pytest.fixture(scope="module")
def minio_container() -> Iterator[DockerContainer]:
    alias = f"mc alias set local {URL} {ACCESS_KEY} {SECRET_KEY}"
    container = (
        DockerContainer(IMAGE)
        .with_name(container_name("minio"))
        .with_env("MINIO_ROOT_USER", ACCESS_KEY)
        .with_env("MINIO_ROOT_PASSWORD", SECRET_KEY)
        .with_command("server /data")
        .waiting_for(ExecWaitStrategy(["sh", "-c", alias]))
    )
    container.start()

    try:
        run_in_container(container, f"{alias} && mc mb local/photos")
        run_in_container(container, 'echo "first order" | mc pipe local/photos/note.txt')

        yield container
    finally:
        container.stop()


def test_backup_writes_an_archive_holding_the_bucket_object(
    make_app: AppFactory,
    minio_container: DockerContainer,
    storage_path: str,
) -> None:
    app = make_app(
        {
            "container_types": {"minio": {"storage_path": storage_path}},
            "containers": [
                {
                    "name": minio_container.get_wrapped_container().name,
                    "type": "minio",
                    "config": {"url": URL, "access_key": ACCESS_KEY, "secret_key": SECRET_KEY},
                }
            ],
        }
    )

    assert MinIO(app).backup()

    archives = sorted(Path(storage_path).rglob("*_photos.tar.gz"))

    assert len(archives) == 1

    with tarfile.open(archives[0]) as archive:
        note = archive.extractfile("./note.txt")

        assert note is not None
        assert note.read().strip() == b"first order"
