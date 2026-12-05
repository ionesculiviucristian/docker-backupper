from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from docker_backupper.datetimes import local_now
from docker_backupper.main import cli
from docker_backupper.models import Config
from tests.conftest import FTPServer, PostgresServer, RSyncServer, run_in_container, use_global_config

RETENTION_DAYS = 7


def configure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    postgres_server: PostgresServer,
    mirrors: dict[str, Any],
) -> Path:
    storage = tmp_path / "postgres"

    use_global_config(
        monkeypatch,
        Config.model_validate(
            {
                "logs": {"level": "DEBUG", "path": str(tmp_path)},
                "retention_days": RETENTION_DAYS,
                "container_types": {"postgres": {"storage_path": str(storage)}},
                "containers": [postgres_server.container_config()],
                "mirrors": mirrors,
            }
        ),
    )

    return storage


def expired_day() -> str:
    return (local_now().date() - timedelta(days=RETENTION_DAYS + 1)).isoformat()


def today() -> str:
    return local_now().date().isoformat()


@pytest.fixture
def ftp_storage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    postgres_server: PostgresServer,
    ftp_server: FTPServer,
) -> Path:
    return configure(monkeypatch, tmp_path, postgres_server, {"ftp": [ftp_server.mirror_config(RETENTION_DAYS)]})


@pytest.fixture
def rsync_storage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    postgres_server: PostgresServer,
    rsync_server: RSyncServer,
) -> Path:
    return configure(monkeypatch, tmp_path, postgres_server, {"rsync": [rsync_server.mirror_config(RETENTION_DAYS)]})


def test_the_backup_command_dumps_locally_mirrors_to_ftp_and_cleans(
    ftp_storage: Path,
    ftp_server: FTPServer,
) -> None:
    mirror_storage = f"{ftp_server.home}/postgres"
    run_in_container(
        ftp_server.container,
        f'mkdir -p "{mirror_storage}/{expired_day()}" && chown -R {ftp_server.username} "{ftp_server.home}"',
    )
    expired_local = ftp_storage / expired_day()
    expired_local.mkdir(parents=True)

    result = CliRunner().invoke(cli, ["backup", "--ftp"])

    assert result.exit_code == 0

    dump = next(ftp_storage.rglob("*_shop.sql.gz"))
    uploaded = f"{mirror_storage}/{today()}/{dump.name}"

    assert ftp_server.exists(uploaded)
    assert run_in_container(ftp_server.container, f'stat -c %s "{uploaded}"').strip() == str(dump.stat().st_size)
    assert not ftp_server.exists(f"{mirror_storage}/{expired_day()}")
    assert not expired_local.exists()
    assert dump.parent.exists()


def test_the_backup_command_mirrors_to_rsync_and_cleans(
    rsync_storage: Path,
    rsync_server: RSyncServer,
) -> None:
    mirror_storage = f"{rsync_server.home}/postgres"
    run_in_container(
        rsync_server.container,
        f'mkdir -p "{mirror_storage}/{expired_day()}" && chown -R {rsync_server.username} "{rsync_server.home}"',
    )

    result = CliRunner().invoke(cli, ["backup", "--rsync"])

    assert result.exit_code == 0

    dump = next(rsync_storage.rglob("*_shop.sql.gz"))

    assert rsync_server.read(f"{mirror_storage}/{today()}/{dump.name}") != ""
    assert not rsync_server.exists(f"{mirror_storage}/{expired_day()}")


def test_the_backup_command_only_mirrors_with_ftp_only(ftp_storage: Path, ftp_server: FTPServer) -> None:
    result = CliRunner().invoke(cli, ["backup", "--ftp-only"])

    assert result.exit_code == 0
    assert list(ftp_storage.rglob("*.sql.gz")) == []
    assert not ftp_server.exists(f"{ftp_server.home}/postgres")


def test_the_postgres_command_dumps_and_mirrors(ftp_storage: Path, ftp_server: FTPServer) -> None:
    result = CliRunner().invoke(cli, ["postgres", "--ftp"])

    assert result.exit_code == 0

    dump = next(ftp_storage.rglob("*_shop.sql.gz"))

    assert ftp_server.exists(f"{ftp_server.home}/postgres/{today()}/{dump.name}")


def test_the_mount_command_archives_a_bind_and_mirrors_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    postgres_server: PostgresServer,
    ftp_server: FTPServer,
) -> None:
    source = tmp_path / "uploads"
    source.mkdir()
    (source / "note.txt").write_text("first order")
    storage = tmp_path / "mounts"

    use_global_config(
        monkeypatch,
        Config.model_validate(
            {
                "logs": {"level": "DEBUG", "path": str(tmp_path)},
                "retention_days": RETENTION_DAYS,
                "containers": [postgres_server.container_config()],
                "mounts": {
                    "storage_path": str(storage),
                    "binds": {"containers": [{"name": "shop", "paths": [{"name": "uploads", "path": str(source)}]}]},
                },
                "mirrors": {"ftp": [ftp_server.mirror_config(RETENTION_DAYS)]},
            }
        ),
    )

    result = CliRunner().invoke(cli, ["mount", "--ftp"])

    assert result.exit_code == 0

    archive = next(storage.rglob("*_shop_uploads.tar.gz"))

    assert ftp_server.exists(f"{ftp_server.home}/mounts/{today()}/{archive.name}")
