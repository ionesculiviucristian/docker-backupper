from pathlib import Path

import pytest

from docker_backupper.App import App
from docker_backupper.exceptions import RSyncConnectionError
from docker_backupper.mirrors.RSync import RSync
from docker_backupper.models import RSyncMirrorConfig
from tests.conftest import AppFactory, RSyncServer, run_in_container


def connected_mirror(app: App, server: RSyncServer) -> RSync:
    mirror = RSync(app, RSyncMirrorConfig.model_validate(server.mirror_config()))
    mirror.connect()

    return mirror


def seed_day_folder(server: RSyncServer, storage: str, day: str) -> None:
    run_in_container(
        server.container,
        f'mkdir -p "{storage}/{day}" && echo hidden > "{storage}/{day}/.profile" '
        f'&& chown -R {server.username} "{server.home}"',
    )


def test_transfer_copies_the_file_into_the_day_folder(
    make_app: AppFactory,
    rsync_server: RSyncServer,
    tmp_path: Path,
) -> None:
    app = make_app({})
    source = tmp_path / "backup.sql.gz"
    source.write_text("first order")

    mirror = connected_mirror(app, rsync_server)

    assert mirror.transfer(str(source), "postgres")

    uploaded = f"{app.generate_backup_path(f'{rsync_server.home}/postgres')}/{source.name}"

    assert rsync_server.read(uploaded) == source.read_text()


def test_list_items_returns_the_day_folders(make_app: AppFactory, rsync_server: RSyncServer) -> None:
    app = make_app({})
    storage = f"{rsync_server.home}/gitlab"
    seed_day_folder(rsync_server, storage, "2020-01-01")
    seed_day_folder(rsync_server, storage, "2020-01-02")

    mirror = connected_mirror(app, rsync_server)

    assert sorted(mirror.list_items(storage)) == ["2020-01-01", "2020-01-02"]


def test_remove_path_items_deletes_the_folder(make_app: AppFactory, rsync_server: RSyncServer) -> None:
    app = make_app({})
    storage = f"{rsync_server.home}/gitlab"
    seed_day_folder(rsync_server, storage, "2020-01-01")

    mirror = connected_mirror(app, rsync_server)
    mirror.remove_path_items(f"{storage}/2020-01-01")

    assert not rsync_server.exists(f"{storage}/2020-01-01")


def test_connect_raises_for_an_unreachable_host(make_app: AppFactory, rsync_server: RSyncServer) -> None:
    app = make_app({})
    config = RSyncMirrorConfig.model_validate({**rsync_server.mirror_config(), "host": "backupper-test-missing"})

    with pytest.raises(RSyncConnectionError):
        RSync(app, config).connect()
