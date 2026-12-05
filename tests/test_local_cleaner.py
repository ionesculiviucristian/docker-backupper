from datetime import timedelta
from pathlib import Path

from docker_backupper.cleaners.LocalCleaner import LocalCleaner
from docker_backupper.datetimes import local_now
from tests.conftest import AppFactory


def day_folder(storage: Path, days_ago: int) -> Path:
    folder = storage / (local_now().date() - timedelta(days=days_ago)).isoformat()
    folder.mkdir(parents=True)
    (folder / "backup.tar.gz").write_text("first order")

    return folder


def test_run_removes_only_the_folders_past_the_retention_window(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({"retention_days": 3})
    kept = [day_folder(tmp_path, days_ago) for days_ago in (0, 1, 2)]
    expired = [day_folder(tmp_path, days_ago) for days_ago in (3, 10)]

    cleaner = LocalCleaner(app, app.config)
    cleaner.add_path(str(tmp_path))
    cleaner.run()

    assert [folder.exists() for folder in kept] == [True, True, True]
    assert [folder.exists() for folder in expired] == [False, False]


def test_run_keeps_folders_that_are_not_named_after_a_day(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({"retention_days": 1})
    day_folder(tmp_path, 10)
    (tmp_path / "latest").mkdir()
    (tmp_path / "notes.txt").write_text("first order")

    cleaner = LocalCleaner(app, app.config)
    cleaner.add_path(str(tmp_path))
    cleaner.run()

    assert (tmp_path / "latest").exists()
    assert (tmp_path / "notes.txt").exists()


def test_a_path_keeps_its_own_retention_window(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({"retention_days": 1})
    storage = tmp_path / "postgres"
    folder = day_folder(storage, 5)

    cleaner = LocalCleaner(app, app.config)
    cleaner.add_path(str(storage), 30)
    cleaner.run()

    assert folder.exists()


def test_a_path_added_twice_keeps_the_first_retention_window(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({"retention_days": 1})
    folder = day_folder(tmp_path, 5)

    cleaner = LocalCleaner(app, app.config)
    cleaner.add_path(str(tmp_path), 30)
    cleaner.add_path(str(tmp_path), 1)
    cleaner.run()

    assert folder.exists()


def test_add_path_expands_the_home_folder(make_app: AppFactory) -> None:
    app = make_app({})

    cleaner = LocalCleaner(app, app.config)
    cleaner.add_path("~/backups")

    assert list(cleaner.paths) == [f"{Path.home()}/backups"]


def test_a_missing_path_is_skipped(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({"retention_days": 1})

    cleaner = LocalCleaner(app, app.config)
    cleaner.add_path(str(tmp_path / "missing"))
    cleaner.run()

    assert not (tmp_path / "missing").exists()


def test_find_date_folders_returns_the_folders_of_one_day(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({})
    postgres = day_folder(tmp_path / "postgres", 4)
    day_folder(tmp_path / "postgres", 0)
    day_folder(tmp_path / "mysql", 1)

    cleaner = LocalCleaner(app, app.config)
    cleaner.add_path(str(tmp_path / "postgres"))
    cleaner.add_path(str(tmp_path / "mysql"))

    assert cleaner.find_date_folders(local_now().date() - timedelta(days=4)) == [str(postgres)]


def test_remove_folders_reports_a_folder_it_cannot_remove(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({})
    folder = day_folder(tmp_path, 0)

    cleaner = LocalCleaner(app, app.config)
    cleaner.remove_folders([str(folder), str(tmp_path / "missing")])

    assert not folder.exists()
    assert app.log_manager.has_errors
