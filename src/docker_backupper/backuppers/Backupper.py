from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import TypedDict, cast

from docker.models.containers import Container

from docker_backupper.App import App
from docker_backupper.backuppers.Docker import docker
from docker_backupper.mirrors.FTP import FTP
from docker_backupper.mirrors.Mirror import Mirror
from docker_backupper.mirrors.RSync import RSync
from docker_backupper.typehints import TypeConfigContainer, TypeConfigMirrorFTP, TypeConfigMirrorRSync


class TypeBackupperConfigProperty(TypedDict):
    local_storage_path: str
    mirror_storage_path: str


class Backupper[T: TypeConfigContainer](ABC):
    app: App
    containers: list[T]

    @property
    @abstractmethod
    def _type(self) -> str | None:
        pass

    @property
    @abstractmethod
    def config(self) -> TypeBackupperConfigProperty:
        pass

    @property
    @abstractmethod
    def subject(self) -> str:
        pass

    @abstractmethod
    def backup(self) -> bool:
        pass

    def __init__(self, app: App) -> None:
        self.app = app
        self.containers = cast(
            list[T],
            [container for container in app.config["containers"] if container and container["type"] == self._type],
        )

    def is_backup_disabled(self) -> bool:
        return len(self.containers) == 0

    def backup_service(self, callback: Callable[[T, Container, str], bool]) -> bool:
        if self.is_backup_disabled():
            self.app.notify_manager.send_warning(
                f"Backing up {self.subject} is disabled because no containers are defined"
            )
            return True

        has_errors = False

        backup_path = self.app.generate_backup_path(self.config["local_storage_path"])

        try:
            Path(backup_path).mkdir(parents=True, exist_ok=True)
        except OSError as ex:
            self.app.notify_manager.send_error(str(ex))
            return False

        self.app.notify_manager.send_action(f"Backing up {self.subject} to {backup_path}")

        for container in self.containers:
            container_name = container["name"]

            docker_container = docker.find_container(container_name)
            if not docker_container:
                has_errors = True
                self.app.notify_manager.send_error(
                    f"{container_name} container not found",
                    padded=True,
                )
                continue

            try:
                has_errors = callback(container, docker_container, backup_path) or has_errors
            except Exception as ex:
                has_errors = True
                self.app.notify_manager.send_error(self.app.get_exception_trace(ex))

        return not has_errors

    @staticmethod
    def run_backupper(
        app: App,
        *,
        ftp_only: bool,
        ftp: bool,
        rsync_only: bool,
        rsync: bool,
        backupper: Backupper[T] | list[Backupper[T]],
    ) -> None:
        backuppers = backupper if isinstance(backupper, list) else [backupper]

        app.notify_manager.send_time(
            f"Started backup at {app.get_current_datetime()} on {app.hostname} {app.external_ip}"
        )

        if not ftp_only and not rsync_only:
            for _backupper in backuppers:
                _backupper.backup()

        transferred_paths: set[str] = set()

        for _backupper in backuppers:
            local_storage_path = _backupper.config["local_storage_path"]

            if local_storage_path in transferred_paths:
                continue

            transferred_paths.add(local_storage_path)

            sources = app.get_backup_file_paths(local_storage_path)
            mirror_storage_path = _backupper.config["mirror_storage_path"]

            mirrors: list[Mirror[TypeConfigMirrorFTP] | Mirror[TypeConfigMirrorRSync]] = []

            if ftp or ftp_only:
                mirrors += [FTP(app, ftp_mirror) for ftp_mirror in app.config["mirrors"]["ftp"]]

            if rsync or rsync_only:
                mirrors += [RSync(app, rsync_mirror) for rsync_mirror in app.config["mirrors"]["rsync"]]

            for mirror in mirrors:
                mirror.connect()

                app.notify_manager.send_action(
                    f"Transferring {_backupper.subject} to {mirror.host} {mirror.name} mirror"
                )

                for source in sources:
                    mirror.transfer(source, mirror_storage_path)

                mirror.quit()

        app.notify_manager.send_time(f"Finished backup at {app.get_current_datetime()}")
        app.notify_manager.send_log_file()
