from datetime import timedelta

from docker_backupper.cleaners.RSyncCleaner import RSyncCleaner
from docker_backupper.datetimes import local_now
from docker_backupper.models import RSyncMirrorConfig
from tests.conftest import AppFactory, RSyncServer, run_in_container

RETENTION_DAYS = 10


def test_retention_removes_only_the_expired_day_folder(make_app: AppFactory, rsync_server: RSyncServer) -> None:
    app = make_app({})
    storage = f"{rsync_server.home}/postgres"
    today = local_now().date()
    expired = (today - timedelta(days=RETENTION_DAYS + 1)).isoformat()
    kept = today.isoformat()

    run_in_container(
        rsync_server.container,
        f'mkdir -p "{storage}/{expired}" "{storage}/{kept}" '
        f'&& echo hidden > "{storage}/{expired}/.profile" '
        f'&& chown -R {rsync_server.username} "{rsync_server.home}"',
    )

    cleaner = RSyncCleaner(app, RSyncMirrorConfig.model_validate(rsync_server.mirror_config(RETENTION_DAYS)))
    cleaner.add_path(storage)
    cleaner.run()

    assert not rsync_server.exists(f"{storage}/{expired}")
    assert rsync_server.exists(f"{storage}/{kept}")
