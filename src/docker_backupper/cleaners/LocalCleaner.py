from functools import cached_property
from pathlib import Path

from fsspec.implementations.local import LocalFileSystem

from docker_backupper.cleaners.FileSystemCleaner import FileSystemCleaner
from docker_backupper.models import Config


class LocalCleaner(FileSystemCleaner[Config]):
    @property
    def subject(self) -> str:
        return "local"

    @cached_property
    def filesystem(self) -> LocalFileSystem:
        return LocalFileSystem()

    def add_path(self, path: str, retention_days: int | None = None) -> None:
        super().add_path(str(Path(path).expanduser()), retention_days)
