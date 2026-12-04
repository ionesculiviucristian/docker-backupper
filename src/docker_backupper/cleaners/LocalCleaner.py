from pathlib import Path

from docker_backupper.cleaners.Cleaner import Cleaner
from docker_backupper.filesystem import remove_path
from docker_backupper.models import Config


class LocalCleaner(Cleaner[Config]):
    @property
    def subject(self) -> str:
        return "local"

    def add_path(self, path: str, retention_days: int | None = None) -> None:
        super().add_path(str(Path(path).expanduser()), retention_days)

    def _list_folders(self, path: str) -> list[str]:
        base_path = Path(path)

        if not base_path.exists():
            return []

        return [entry.name for entry in base_path.iterdir() if entry.is_dir()]

    def _remove_folder(self, path: str) -> None:
        remove_path(path)
