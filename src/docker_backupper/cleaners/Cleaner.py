import re
from abc import ABC, abstractmethod
from datetime import date, timedelta

from docker_backupper.App import App
from docker_backupper.datetimes import local_now
from docker_backupper.typehints import TypeConfigRetention

FOLDER_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


class Cleaner[TypeConfigCleaner: TypeConfigRetention](ABC):
    app: App
    config: TypeConfigCleaner
    paths: list[tuple[str, int]]

    def __init__(self, app: App, config: TypeConfigCleaner) -> None:
        self.app = app
        self.config = config
        self.paths = []

    @property
    @abstractmethod
    def subject(self) -> str:
        pass

    @abstractmethod
    def _list_folders(self, path: str) -> list[str]:
        pass

    @abstractmethod
    def _remove_folder(self, path: str) -> None:
        pass

    def add_path(self, path: str, retention_days: int | None = None) -> None:
        self.paths.append((path, retention_days or self.config["retention_days"]))

    def run(self) -> None:
        if len(self.paths) == 0:
            self.app.notify_manager.send_warning(
                f"No paths set when running {self.subject} cleaning",
                padded=True,
            )
            return

        for path, retention_days in self.paths:
            self.__remove_backups(path, retention_days)

    def get_removable_folders(self, path: str, folders: list[str], retention_days: int) -> list[str]:
        removable_folders: list[str] = []

        today = local_now().date()
        threshold_date = today - timedelta(days=retention_days - 1)

        for folder in folders:
            if FOLDER_DATE_PATTERN.match(folder):
                folder_date = date.fromisoformat(folder)

                if folder_date < threshold_date:
                    removable_folders.append(f"{path}/{folder}")

        removable_folders.sort()

        return removable_folders

    def __remove_backups(self, path: str, retention_days: int) -> None:
        removable_paths = self.get_removable_folders(path, self._list_folders(path), retention_days)

        if len(removable_paths) == 0:
            self.app.notify_manager.send_info(
                f"No backups older than {retention_days} days found in {path}",
                padded=True,
            )
            return

        self.app.notify_manager.send_action(
            f"Removing backups older than {retention_days} days from {path}",
            padded=True,
        )

        for removable_path in removable_paths:
            try:
                self._remove_folder(removable_path)
                self.app.notify_manager.send_success(
                    f"{removable_path}: removed successfully",
                    padded=True,
                )
            except Exception as ex:
                self.app.notify_manager.send_error(
                    f"{removable_path}: {ex!s}",
                    padded=True,
                )
