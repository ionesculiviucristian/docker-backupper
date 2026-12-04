from docker.models.containers import Container

from docker_backupper.backuppers.ContainerBackupper import ContainerBackupper
from docker_backupper.backuppers.Docker import docker
from docker_backupper.exceptions import (
    BackupFileError,
    ContainerCopyError,
    ContainerSaveError,
)
from docker_backupper.filesystem import create_tar_gz, remove_path
from docker_backupper.typehints import TypeConfigContainerRedis, TypeConfigContainerTypeName


class Redis(ContainerBackupper[TypeConfigContainerRedis]):
    @property
    def _type(self) -> TypeConfigContainerTypeName:
        return "redis"

    @property
    def subject(self) -> str:
        return "Redis data"

    def backup(self) -> bool:
        def callback(
            container: TypeConfigContainerRedis,
            docker_container: Container,
            backup_path: str,
        ) -> bool:
            has_errors = False

            self.app.notify_manager.send_info(
                f"Starting backup for {container['name']} container",
                padded=True,
            )

            try:
                self.__export_container_database(container, docker_container, backup_path)
                self.app.notify_manager.send_success(
                    f"{self.subject}: backed up successfully",
                    padded=True,
                )
            except Exception as ex:
                has_errors = True
                self.app.notify_manager.send_error(
                    f"{self.subject}: {self.app.get_exception_trace(ex)}",
                    padded=True,
                )

            return has_errors

        return self.backup_service(callback)

    def __export_container_database(
        self,
        container: TypeConfigContainerRedis,
        docker_container: Container,
        path: str,
    ) -> None:
        backup_file = f"{self.app.backup_prefix}_{container['name']}_data.tar.gz"

        command = """
        sh -c '
            set -eu;
            redis-cli --no-auth-warning SAVE;
        '
        """

        exit_code, output = docker.container_exec(
            docker_container,
            command,
            environment={"REDISCLI_AUTH": container["config"]["password"]},
        )

        if exit_code != 0:
            raise ContainerSaveError(container["name"], self.subject, output)

        try:
            docker.copy_from_container(docker_container, "/data/dump.rdb", path)
        except Exception as ex:
            raise ContainerCopyError(container["name"], self.subject, path, str(ex)) from ex

        dump_path = f"{path}/dump.rdb"

        try:
            create_tar_gz(f"{path}/{backup_file}", dump_path, "dump.rdb")
        except OSError as ex:
            raise BackupFileError(path, backup_file) from ex

        try:
            remove_path(dump_path)
        except OSError as ex:
            self.app.log_manager.warning(f"Unable to remove {dump_path} file: {ex!s}")
