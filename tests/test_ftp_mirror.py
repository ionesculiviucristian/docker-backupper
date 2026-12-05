import hashlib
import os
from pathlib import Path

from docker_backupper.App import App
from docker_backupper.mirrors.FTP import FTP
from docker_backupper.models import FTPMirrorConfig
from tests.conftest import AppFactory, FTPServer, VsftpdServer, run_in_container

CHUNK_BUSTING_SIZE_BYTES = 12 * 1024 * 1024


def connected_mirror(app: App, server: FTPServer) -> FTP:
    mirror = FTP(app, FTPMirrorConfig.model_validate(server.mirror_config()))
    mirror.connect()

    return mirror


def seed_day_folder(server: FTPServer, day: str) -> None:
    run_in_container(
        server.container,
        f'mkdir -p "{day}/nested" '
        f'&& echo hidden > "{day}/.profile" '
        f'&& echo hidden > "{day}/nested/.bashrc" '
        f'&& echo visible > "{day}/backup.tar" '
        f'&& chown -R mirror:mirror "{day}"',
    )


def test_transfer_uploads_a_file_larger_than_one_chunk_unchanged(
    make_app: AppFactory,
    ftp_server: FTPServer,
    tmp_path: Path,
) -> None:
    app = make_app({})
    source = tmp_path / "backup.tar.gz"
    source.write_bytes(os.urandom(CHUNK_BUSTING_SIZE_BYTES))

    mirror = connected_mirror(app, ftp_server)

    assert mirror.transfer(str(source), "postgres")

    mirror.quit()

    uploaded = f"{app.generate_backup_path(f'{ftp_server.home}/postgres')}/{source.name}"
    remote_digest = run_in_container(ftp_server.container, f'sha256sum "{uploaded}"').split()[0]

    assert remote_digest == hashlib.sha256(source.read_bytes()).hexdigest()


def test_transfer_opens_a_single_data_connection_per_file(
    make_app: AppFactory,
    ftp_server: VsftpdServer,
    tmp_path: Path,
) -> None:
    app = make_app({})
    source = tmp_path / "backup.tar.gz"
    source.write_bytes(os.urandom(CHUNK_BUSTING_SIZE_BYTES))

    mirror = connected_mirror(app, ftp_server)
    mirror.transfer(str(source), "postgres")
    mirror.quit()

    assert ftp_server.log().count('"STOR ') == 1


def test_list_items_sees_hidden_entries(make_app: AppFactory, ftp_server: FTPServer) -> None:
    app = make_app({})
    day = f"{ftp_server.home}/2020-01-01"
    seed_day_folder(ftp_server, day)

    mirror = connected_mirror(app, ftp_server)
    entries = sorted(mirror.list_items(day))

    mirror.quit()

    assert entries == [".profile", "backup.tar", "nested"]


def test_remove_path_items_deletes_a_folder_that_holds_hidden_files(
    make_app: AppFactory,
    ftp_server: FTPServer,
) -> None:
    app = make_app({})
    day = f"{ftp_server.home}/2020-01-01"
    seed_day_folder(ftp_server, day)

    mirror = connected_mirror(app, ftp_server)
    mirror.remove_path_items(day)
    mirror.quit()

    assert not ftp_server.exists(day)
    assert ftp_server.exists(ftp_server.home)


def test_list_items_names_a_symlink_without_its_target(make_app: AppFactory, ftp_server: FTPServer) -> None:
    app = make_app({})
    day = f"{ftp_server.home}/2020-01-01"
    run_in_container(
        ftp_server.container,
        f'mkdir -p "{day}" && echo payload > "{day}/backup.tar" && ln -s backup.tar "{day}/latest.tar"',
    )

    mirror = connected_mirror(app, ftp_server)

    try:
        assert sorted(mirror.list_items(day)) == ["backup.tar", "latest.tar"]
    finally:
        mirror.quit()


def test_transfer_fails_when_the_mirror_refuses_the_folder(
    make_app: AppFactory,
    ftp_server: FTPServer,
    tmp_path: Path,
) -> None:
    app = make_app({})
    source = tmp_path / "backup.sql.gz"
    source.write_text("first order")
    run_in_container(ftp_server.container, f'chown root:root "{ftp_server.home}" && chmod 555 "{ftp_server.home}"')

    mirror = connected_mirror(app, ftp_server)

    try:
        assert not mirror.transfer(str(source), "postgres")
    finally:
        mirror.quit()

    assert "Unable to create" in Path(app.log_manager.file_logger.log_path).read_text()
