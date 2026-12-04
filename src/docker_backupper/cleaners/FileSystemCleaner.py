from abc import abstractmethod
from pathlib import Path

from fsspec import AbstractFileSystem

from docker_backupper.cleaners.Cleaner import Cleaner
from docker_backupper.models import RetentionConfig


class FileSystemCleaner[CleanerConfigT: RetentionConfig](Cleaner[CleanerConfigT]):
    @property
    @abstractmethod
    def filesystem(self) -> AbstractFileSystem:
        pass

    def _list_folders(self, path: str) -> list[str]:
        try:
            entries = self.filesystem.ls(path, detail=True)
        except FileNotFoundError:
            return []

        # A symlink to a directory is typed as "other", and the cleaner has to see it to expire it.
        return [Path(entry["name"]).name for entry in entries if entry["type"] != "file"]

    def _remove_folder(self, path: str) -> None:
        self.filesystem.rm(path, recursive=True)
