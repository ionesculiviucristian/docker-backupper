from datetime import date
from typing import Protocol

from .Cleaner import Cleaner
from .FTPCleaner import FTPCleaner
from .LocalCleaner import LocalCleaner
from .RSyncCleaner import RSyncCleaner


class CleanerInstance(Protocol):
    def add_path(self, path: str, retention_days: int | None = None) -> None: ...

    def find_date_folders(self, folder_date: date) -> list[str]: ...

    def remove_folders(self, folders: list[str]) -> None: ...


__all__ = ["Cleaner", "CleanerInstance", "FTPCleaner", "LocalCleaner", "RSyncCleaner"]
