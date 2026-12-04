from pathlib import Path
from typing import Never, TypedDict

from docker.models.containers import Container

from docker_backupper.backuppers.Backupper import Backupper, TypeBackupperConfigProperty
from docker_backupper.backuppers.Docker import TypeDockerMount, docker


class TypeVolumeInfo(TypedDict):
    container: Container
    attrs: TypeDockerMount


class Volume(Backupper[Never]):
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
        return "Docker volume mounts"

    def is_backup_disabled(self) -> bool:
        return len(self.app.config["mounts"]["volumes"]) == 0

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

        for volume in self.app.config["mounts"]["volumes"]:
            result = docker.find_volume(volume)

            if not result:
                self.app.notify_manager.send_error(
                    f"{volume} mount not found",
                    padded=True,
                )
                has_errors = True
                continue

            mount, container = result

            try:
                self.__backup_mount(mount, container, backup_path)
                self.app.notify_manager.send_success(
                    f"{volume}: backed up successfully",
                    padded=True,
                )
            except Exception as ex:
                has_errors = True
                self.app.notify_manager.send_error(
                    f"{volume}: {self.app.get_exception_trace(ex)}",
                    padded=True,
                )

        return not has_errors

    def __backup_mount(self, mount: TypeDockerMount, container: Container, path: str) -> None:
        docker.backup_volume(
            f"{self.app.backup_prefix}_{container.name}_{mount['Name']}",
            mount["Source"],
            path,
        )
