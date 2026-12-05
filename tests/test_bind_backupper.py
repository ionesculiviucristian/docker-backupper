import tarfile
from pathlib import Path

import pytest

from docker_backupper.App import App
from docker_backupper.backuppers.mounts.Bind import Bind
from tests.conftest import AppFactory


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "uploads"
    path.mkdir()
    (path / "note.txt").write_text("first order")

    return path


def bind_app(make_app: AppFactory, storage: Path, source: Path) -> App:
    return make_app(
        {
            "mounts": {
                "storage_path": str(storage),
                "binds": {"containers": [{"name": "shop", "paths": [{"name": "uploads", "path": str(source)}]}]},
            }
        }
    )


def test_backup_writes_an_archive_of_the_bound_folder(
    make_app: AppFactory,
    tmp_path: Path,
    source: Path,
) -> None:
    storage = tmp_path / "mounts"
    app = bind_app(make_app, storage, source)

    assert Bind(app).backup()

    archives = list(Path(app.generate_backup_path(str(storage))).glob("*.tar.gz"))

    assert [archive.name for archive in archives] == [f"{app.backup_prefix}_shop_uploads.tar.gz"]

    with tarfile.open(archives[0]) as archive:
        assert "data/note.txt" in archive.getnames()
        member = archive.extractfile("data/note.txt")

        assert member is not None
        assert member.read() == b"first order"


def test_backup_fails_when_the_bound_folder_is_missing(make_app: AppFactory, tmp_path: Path) -> None:
    storage = tmp_path / "mounts"
    app = bind_app(make_app, storage, tmp_path / "missing")

    assert not Bind(app).backup()
    assert list(Path(app.generate_backup_path(str(storage))).glob("*.tar.gz")) == []


def test_backup_is_disabled_without_bound_folders(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({"mounts": {"storage_path": str(tmp_path / "mounts")}})
    backupper = Bind(app)

    assert backupper.is_backup_disabled()
    assert backupper.backup()
    assert not (tmp_path / "mounts").exists()
