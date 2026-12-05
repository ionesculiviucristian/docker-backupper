from datetime import date
from pathlib import Path

import pytest
from click.testing import CliRunner

from docker_backupper.commands.clear_backups import clear_backups, parse_backup_date
from docker_backupper.datetimes import local_now
from docker_backupper.models import Config, ContainerTypeName
from tests.conftest import use_global_config

CONTAINER_TYPES: tuple[ContainerTypeName, ...] = (
    "gitlab",
    "minio",
    "mongo",
    "mysql",
    "postgres",
    "rabbitmq",
    "redis",
)


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "backups"
    config = Config.model_validate(
        {
            "logs": {"level": "DEBUG", "path": str(tmp_path)},
            "mounts": {"storage_path": str(path)},
            "container_types": {name: {"storage_path": str(path)} for name in CONTAINER_TYPES},
        }
    )
    use_global_config(monkeypatch, config)

    return path


def day_folder(storage: Path, day: str) -> Path:
    folder = storage / day
    folder.mkdir(parents=True)
    (folder / "backup.tar.gz").write_text("first order")

    return folder


def test_parse_backup_date_reads_an_iso_day() -> None:
    assert parse_backup_date("2020-01-01") == date(2020, 1, 1)


def test_parse_backup_date_reads_the_today_keyword() -> None:
    assert parse_backup_date("today") == local_now().date()


def test_the_command_removes_the_given_day(storage: Path) -> None:
    folder = day_folder(storage, "2020-01-01")
    kept = day_folder(storage, "2020-01-02")

    result = CliRunner().invoke(clear_backups, ["--date", "2020-01-01", "--yes"])

    assert result.exit_code == 0
    assert not folder.exists()
    assert kept.exists()


def test_the_command_keeps_everything_when_the_confirmation_is_denied(storage: Path) -> None:
    folder = day_folder(storage, "2020-01-01")

    result = CliRunner().invoke(clear_backups, ["--date", "2020-01-01"], input="n\n")

    assert result.exit_code == 1
    assert folder.exists()


def test_the_command_removes_the_day_after_the_confirmation(storage: Path) -> None:
    folder = day_folder(storage, "2020-01-01")

    result = CliRunner().invoke(clear_backups, ["--date", "2020-01-01"], input="y\n")

    assert result.exit_code == 0
    assert not folder.exists()


@pytest.mark.usefixtures("storage")
def test_the_command_rejects_a_day_that_is_not_a_date() -> None:
    result = CliRunner().invoke(clear_backups, ["--date", "01-01-2020", "--yes"])

    assert result.exit_code == 2
    assert "YYYY-MM-DD" in result.output


def test_the_command_reports_a_day_without_backups(storage: Path) -> None:
    result = CliRunner().invoke(clear_backups, ["--date", "2020-01-01", "--yes"])

    assert result.exit_code == 0
    assert not storage.exists()
