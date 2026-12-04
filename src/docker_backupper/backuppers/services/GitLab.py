from pathlib import Path

from docker.models.containers import Container

from docker_backupper.backuppers.ContainerBackupper import ContainerBackupper
from docker_backupper.backuppers.Docker import docker
from docker_backupper.exceptions import (
    ContainerCopyError,
    GitLabConfigBackupError,
    GitLabDataBackupError,
)
from docker_backupper.filesystem import remove_path
from docker_backupper.typehints import TypeConfigContainerGitlab, TypeConfigContainerTypeName


class GitLab(ContainerBackupper[TypeConfigContainerGitlab]):
    @property
    def _type(self) -> TypeConfigContainerTypeName:
        return "gitlab"

    @property
    def subject(self) -> str:
        return "GitLab config and data"

    def backup(self) -> bool:
        def callback(
            _: TypeConfigContainerGitlab,
            docker_container: Container,
            backup_path: str,
        ) -> bool:
            has_errors = False

            try:
                self.__backup_config(docker_container, backup_path)
                self.__fix_permissions(backup_path)
                self.app.notify_manager.send_success(
                    "GitLab config: backed up successfully",
                    padded=True,
                )
            except Exception as ex:
                has_errors = True
                self.app.notify_manager.send_error(
                    f"GitLab config: {ex!s}",
                    padded=True,
                )

            try:
                self.__backup_data(docker_container, backup_path)
                self.__fix_permissions(backup_path)
                self.app.notify_manager.send_success(
                    "GitLab data: backed up successfully",
                    padded=True,
                )
            except Exception as ex:
                has_errors = True
                self.app.notify_manager.send_error(
                    f"GitLab data: {ex!s}",
                    padded=True,
                )

            return has_errors

        return self.backup_service(callback)

    def __backup_config(self, container: Container, backup_path: str) -> None:
        exit_code, output = docker.container_exec(container, "gitlab-ctl backup-etc")
        if exit_code != 0:
            raise GitLabConfigBackupError(output)

        try:
            docker.copy_from_container(container, "/etc/gitlab/config_backup", backup_path)
        except Exception as ex:
            raise ContainerCopyError(container.name, "Gitlab config", backup_path, str(ex)) from ex

        exit_code, _ = docker.container_exec(
            container,
            '/bin/bash -c "rm -f /etc/gitlab/config_backup/*.tar"',
            user="root",
        )
        if exit_code != 0:
            self.app.log_manager.warning(f"Unable to remove GitLab config backups from {container.name} container")

    def __backup_data(self, container: Container, backup_path: str) -> None:
        self.__clear_gitlab_backups(container)

        exit_code, output = docker.container_exec(container, "gitlab-backup")
        if exit_code != 0:
            raise GitLabDataBackupError(output)

        try:
            docker.copy_from_container(container, "/var/opt/gitlab/backups", backup_path)
        except Exception as ex:
            remove_path(f"{backup_path}/backups")
            self.__clear_gitlab_backups(container)
            raise ContainerCopyError(container.name, "Gitlab data", backup_path, str(ex)) from ex

        self.__clear_gitlab_backups(container)

    def __clear_gitlab_backups(self, container: Container) -> None:
        exit_code, _ = docker.container_exec(
            container,
            '/bin/bash -c "rm -f /var/opt/gitlab/backups/*.tar"',
            user="root",
        )
        if exit_code != 0:
            self.app.log_manager.warning(f"Unable to remove GitLab data backups from {container.name} container")

    def __fix_permissions(self, backup_path: str) -> None:
        backups_path = Path(f"{backup_path}/backups")

        for target in (backups_path, *backups_path.rglob("*")):
            try:
                target.chmod(0o775 if target.is_dir() else 0o644)
            except OSError as ex:
                self.app.log_manager.warning(f"Unable to set permissions on {target}: {ex!s}")
