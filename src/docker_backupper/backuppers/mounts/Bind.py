from pathlib import Path
from typing import Never

from docker_backupper.backuppers.Backupper import Backupper, TypeBackupperConfigProperty
from docker_backupper.backuppers.Docker import docker
from docker_backupper.typehints import (
    TypeConfigMountBindContainer,
    TypeConfigMountBindContainerPath,
)


class Bind(Backupper[Never]):
    @property
    def _type(self) -> None:
        return None

    @property
    def config(self) -> TypeBackupperConfigProperty:
        return {
            "local_storage_path": self.app.config["mounts"]["storage_path"],
            "mirror_storage_path": "mounts",
        }

    @property
    def subject(self) -> str:
        return "Docker bind mounts"

    def is_backup_disabled(self) -> bool:
        return len(self.app.config["mounts"]["binds"]["containers"]) == 0

    def backup(self) -> bool:
        if self.is_backup_disabled():
            self.app.notify_manager.send_warning(
                f"Backing up {self.subject} is disabled because no entries are defined"
            )
            return True

        has_errors = False

        backup_path = self.app.generate_backup_path(self.app.config["mounts"]["storage_path"])

        try:
            Path(backup_path).mkdir(parents=True, exist_ok=True)
        except OSError as ex:
            self.app.notify_manager.send_error(str(ex))
            return False

        self.app.notify_manager.send_action(f"Backing up {self.subject} to {backup_path}")

        for container in self.app.config["mounts"]["binds"]["containers"]:
            for path in container["paths"]:
                if not Path(path["path"]).exists():
                    self.app.notify_manager.send_error(f"Bind mount {path['path']} not found")
                    has_errors = True
                    continue

                try:
                    self.__backup_mount(container, path, backup_path)
                    self.app.notify_manager.send_success(
                        f"{path['path']}: backed up successfully",
                        padded=True,
                    )
                except Exception as ex:
                    has_errors = True
                    self.app.notify_manager.send_error(
                        f"{path['path']}: {self.app.get_exception_trace(ex)}",
                        padded=True,
                    )

        return not has_errors

    def __backup_mount(
        self,
        container: TypeConfigMountBindContainer,
        path: TypeConfigMountBindContainerPath,
        backup_path: str,
    ) -> None:
        docker.backup_volume(
            f"{self.app.backup_prefix}_{container['name']}_{path['name']}",
            path["path"],
            backup_path,
        )
