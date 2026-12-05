import tarfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer

from docker_backupper.backuppers.Docker import docker
from docker_backupper.backuppers.mounts.Volume import Volume
from tests.conftest import AppFactory, container_name, run_in_container


@pytest.fixture
def mounted_volume() -> Iterator[str]:
    volume = docker.client.volumes.create(name=container_name("volume-data"))
    container = (
        DockerContainer("alpine:3.22")
        .with_name(container_name("volume"))
        .with_command("sleep 600")
        .with_volume_mapping(volume.name, "/data", "rw")
    )
    container.start()

    try:
        run_in_container(container, 'echo "first order" > /data/note.txt')

        yield volume.name
    finally:
        container.stop()
        volume.remove(force=True)


def test_backup_writes_an_archive_of_the_mounted_volume(
    make_app: AppFactory,
    tmp_path: Path,
    mounted_volume: str,
) -> None:
    storage = tmp_path / "mounts"
    app = make_app({"mounts": {"storage_path": str(storage), "volumes": [mounted_volume]}})

    assert Volume(app).backup()

    archives = list(Path(app.generate_backup_path(str(storage))).glob("*.tar.gz"))

    assert len(archives) == 1
    assert archives[0].name.endswith(f"_{mounted_volume}.tar.gz")

    with tarfile.open(archives[0]) as archive:
        member = archive.extractfile("data/note.txt")

        assert member is not None
        assert member.read() == b"first order\n"


def test_backup_fails_when_no_container_mounts_the_volume(make_app: AppFactory, tmp_path: Path) -> None:
    storage = tmp_path / "mounts"
    app = make_app({"mounts": {"storage_path": str(storage), "volumes": ["backupper-test-missing-volume"]}})

    assert not Volume(app).backup()
    assert list(Path(app.generate_backup_path(str(storage))).glob("*.tar.gz")) == []


def test_backup_is_disabled_without_volumes(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({"mounts": {"storage_path": str(tmp_path / "mounts")}})
    backupper = Volume(app)

    assert backupper.is_backup_disabled()
    assert backupper.backup()
    assert not (tmp_path / "mounts").exists()
