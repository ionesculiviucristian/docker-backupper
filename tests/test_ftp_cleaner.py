from datetime import timedelta

from docker_backupper.cleaners.FTPCleaner import FTPCleaner
from docker_backupper.datetimes import local_now
from docker_backupper.models import FTPMirrorConfig
from tests.conftest import AppFactory, FTPServer, run_in_container

RETENTION_DAYS = 10


def test_retention_removes_an_expired_day_folder_that_holds_hidden_files(
    make_app: AppFactory,
    ftp_server: FTPServer,
) -> None:
    app = make_app({})
    storage = f"{ftp_server.home}/gitlab"
    today = local_now().date()
    expired = (today - timedelta(days=RETENTION_DAYS + 1)).isoformat()
    kept = today.isoformat()

    for day in (expired, kept):
        run_in_container(
            ftp_server.container,
            f'mkdir -p "{storage}/{day}" && echo hidden > "{storage}/{day}/.profile"',
        )

    run_in_container(ftp_server.container, f'chown -R mirror:mirror "{storage}"')

    cleaner = FTPCleaner(app, FTPMirrorConfig.model_validate(ftp_server.mirror_config(RETENTION_DAYS)))
    cleaner.add_path(storage)
    cleaner.run()

    assert not ftp_server.exists(f"{storage}/{expired}")
    assert ftp_server.exists(f"{storage}/{kept}")
