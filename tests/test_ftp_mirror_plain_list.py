from ftplib import error_perm
from pathlib import Path

import pytest

from docker_backupper.mirrors.FTP import FTP
from docker_backupper.models import FTPMirrorConfig
from tests.conftest import AppFactory, FTPServer, run_in_container


def seeded_mirror(make_app: AppFactory, server: FTPServer) -> FTP:
    run_in_container(
        server.container,
        f'mkdir -p "{server.home}/2020-01-01" '
        f'&& echo hidden > "{server.home}/2020-01-01/.profile" '
        f'&& echo payload > "{server.home}/2020-01-01/backup.tar"',
    )

    mirror = FTP(make_app({}), FTPMirrorConfig.model_validate(server.mirror_config()))
    mirror.connect()

    return mirror


def test_the_server_refuses_list_all(plain_ftp_server: FTPServer) -> None:
    client = plain_ftp_server.client()

    try:
        with pytest.raises(error_perm):
            client.retrlines("LIST -a .", lambda _: None)
    finally:
        client.quit()


def test_list_items_falls_back_to_a_plain_list(make_app: AppFactory, plain_ftp_server: FTPServer) -> None:
    mirror = seeded_mirror(make_app, plain_ftp_server)

    try:
        assert mirror.list_items(plain_ftp_server.home) == ["2020-01-01"]
        assert sorted(mirror.list_items(f"{plain_ftp_server.home}/2020-01-01")) == [".profile", "backup.tar"]
    finally:
        mirror.quit()


def test_remove_path_items_works_without_list_all(make_app: AppFactory, plain_ftp_server: FTPServer) -> None:
    mirror = seeded_mirror(make_app, plain_ftp_server)

    try:
        mirror.remove_path_items(f"{plain_ftp_server.home}/2020-01-01")
    finally:
        mirror.quit()

    assert not plain_ftp_server.exists(f"{plain_ftp_server.home}/2020-01-01")


def test_transfer_reaches_the_mirror(
    make_app: AppFactory,
    plain_ftp_server: FTPServer,
    tmp_path: Path,
) -> None:
    mirror = seeded_mirror(make_app, plain_ftp_server)
    source = tmp_path / "backup.sql.gz"
    source.write_text("first order")

    try:
        assert mirror.transfer(str(source), "postgres")
    finally:
        mirror.quit()

    uploaded = f"{plain_ftp_server.home}/postgres/{mirror.app.generate_backup_path('.').split('/')[-1]}/{source.name}"

    assert plain_ftp_server.read(uploaded) == "first order"
