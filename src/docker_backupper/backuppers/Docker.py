import re
import tarfile
from functools import cached_property
from tempfile import NamedTemporaryFile
from typing import Literal, NotRequired, TypedDict, cast

import docker as docker_lib
from docker import DockerClient
from docker.models.containers import Container
from docker.types.services import Mount

from docker_backupper.App import app

BACKUP_IMAGE = "alpine:3.22"


class TypeDockerMount(TypedDict):
    Type: str
    Name: NotRequired[str]
    Source: str
    Destination: str


class TypeDockerContainerInspectResult(TypedDict):
    Mounts: list[TypeDockerMount]


class TypeDockerBuildCachePruneResult(TypedDict):
    CachesDeleted: list[str] | None
    SpaceReclaimed: int


class TypeDockerContainersPruneResult(TypedDict):
    ContainersDeleted: list[str] | None
    SpaceReclaimed: int


class TypeDockerImagesPruneResult(TypedDict):
    ImagesDeleted: list[dict[Literal["Deleted", "Untagged"], str]] | None
    SpaceReclaimed: int


class TypeDockerNetworksPruneResult(TypedDict):
    NetworksDeleted: list[str] | None


class TypeDockerVolumesPruneResult(TypedDict):
    VolumesDeleted: list[str]
    SpaceReclaimed: int


class Docker:
    @cached_property
    def client(self) -> DockerClient:
        return docker_lib.from_env()

    def find_volume(self, volume: str) -> tuple[TypeDockerMount, Container] | None:
        for container in self.client.containers.list():
            for mount in self.get_container_mounts(container):
                if mount["Type"] == "volume" and mount["Name"] == volume:
                    return mount, container

        return None

    def backup_volume(
        self,
        filename: str,
        from_source: str,
        to_source: str,
    ) -> bytes:
        command = f"sh -c 'tar -czf /backup/{filename}.tar.gz /data'"

        app.log_manager.debug(f"Running {command} inside temporary container")

        return self.client.containers.run(
            BACKUP_IMAGE,
            remove=True,
            working_dir="/",
            command=command,
            mounts=[
                Mount(
                    type="bind",
                    source=from_source,
                    target="/data",
                ),
                Mount(
                    type="bind",
                    source=to_source,
                    target="/backup",
                ),
            ],
        )

    def container_exec(
        self,
        container: Container,
        command: str,
        user: str = "",
        environment: dict[str, str] | None = None,
    ) -> tuple[int, str]:
        exit_code, output = container.exec_run(command, user=user, environment=environment)

        exit_code = cast(int, exit_code)
        output = cast(bytes, output)
        output = output.decode("utf-8", errors="ignore").strip()

        command = re.sub(r"\s+", " ", command).strip()

        app.log_manager.debug(
            f"Executing `{command}` in {container.name} as user `{user}` returned {exit_code} and outputted {output}"
        )

        return exit_code, output

    def find_container(self, container: str) -> Container | None:
        for docker_container in self.client.containers.list():
            if docker_container.name == container:
                return docker_container

        return None

    def get_container_mounts(self, container: Container) -> list[TypeDockerMount]:
        if container.id is None:
            return []

        container_info = cast(
            TypeDockerContainerInspectResult,
            self.client.api.inspect_container(container.id),
        )

        return container_info.get("Mounts", [])

    @staticmethod
    def copy_from_container(container: Container, source: str, destination: str) -> None:
        stream, _ = container.get_archive(source)

        with NamedTemporaryFile(suffix=".tar") as archive:
            for chunk in stream:
                archive.write(chunk)
            archive.flush()
            archive.seek(0)

            with tarfile.open(archive.name) as tar:
                tar.extractall(destination, filter="data")


docker = Docker()
