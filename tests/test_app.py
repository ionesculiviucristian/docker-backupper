from pathlib import Path

from docker_backupper.App import COMMAND_NOT_EXECUTED_CODE
from docker_backupper.datetimes import local_now
from tests.conftest import AppFactory


def test_run_command_returns_the_output_of_a_successful_command(make_app: AppFactory) -> None:
    app = make_app({})

    exit_code, stdout, stderr = app.run_command(["printf", "first order"])

    assert (exit_code, stdout, stderr) == (0, "first order", "")


def test_run_command_returns_the_failure_of_a_failing_command(make_app: AppFactory) -> None:
    app = make_app({})

    exit_code, stdout, stderr = app.run_command(["sh", "-c", "echo broken >&2; exit 3"])

    assert (exit_code, stdout, stderr) == (3, "", "broken")


def test_run_command_reports_a_missing_executable(make_app: AppFactory) -> None:
    app = make_app({})

    exit_code, stdout, stderr = app.run_command(["docker-backupper-missing-command"])

    assert exit_code == COMMAND_NOT_EXECUTED_CODE
    assert stdout == ""
    assert stderr != ""


def test_generate_backup_path_appends_todays_folder(make_app: AppFactory) -> None:
    app = make_app({})
    today = local_now().strftime("%Y-%m-%d")

    assert app.generate_backup_path("/srv/backups") == f"/srv/backups/{today}"


def test_generate_backup_path_expands_the_home_folder(make_app: AppFactory) -> None:
    app = make_app({})

    assert app.generate_backup_path("~/backups").startswith(str(Path.home()))


def test_get_backup_file_paths_finds_every_file_of_todays_folder(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({})
    backup_path = Path(app.generate_backup_path(str(tmp_path)))
    (backup_path / "nested").mkdir(parents=True)
    (backup_path / "backup.tar.gz").write_text("first order")
    (backup_path / "nested" / "dump.sql.gz").write_text("second order")

    assert sorted(app.get_backup_file_paths(str(tmp_path))) == [
        str(backup_path / "backup.tar.gz"),
        str(backup_path / "nested" / "dump.sql.gz"),
    ]


def test_get_backup_file_paths_is_empty_without_a_backup_folder(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({})

    assert app.get_backup_file_paths(str(tmp_path / "missing")) == []


def test_get_exception_trace_holds_the_message_and_the_type(make_app: AppFactory) -> None:
    app = make_app({})
    error = RuntimeError("transfer timed out")

    trace = app.get_exception_trace(error)

    assert "RuntimeError" in trace
    assert "transfer timed out" in trace


def test_the_backup_prefix_carries_todays_date(make_app: AppFactory) -> None:
    app = make_app({})

    assert app.backup_prefix.endswith(local_now().strftime("%Y_%m_%d"))
