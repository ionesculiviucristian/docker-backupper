import shutil
import tarfile
from pathlib import Path


def create_tar_gz(archive_path: str, source: str, arcname: str) -> None:
    with tarfile.open(archive_path, "w:gz") as tar:
        tar.add(source, arcname=arcname)


def directory_size(path: str) -> int:
    return sum(entry.stat().st_size for entry in Path(path).rglob("*") if entry.is_file())


def remove_path(path: str) -> None:
    target = Path(path)

    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
        return

    target.unlink(missing_ok=True)
