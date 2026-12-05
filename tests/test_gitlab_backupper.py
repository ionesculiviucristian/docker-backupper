import stat
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.image import DockerImage
from testcontainers.core.wait_strategies import ExecWaitStrategy

from docker_backupper.App import App
from docker_backupper.backuppers.services.GitLab import GitLab
from tests.conftest import IMAGES_PATH, AppFactory, container_name, run_in_container

HIDDEN_FILES = (".bash_logout", ".bashrc", ".profile")


@pytest.fixture(scope="session")
def gitlab_image() -> Iterator[str]:
    with DockerImage(path=IMAGES_PATH / "gitlab", tag="backupper-test-gitlab:latest", clean_up=False) as image:
        yield str(image)


@pytest.fixture
def gitlab_container(gitlab_image: str) -> Iterator[DockerContainer]:
    container = (
        DockerContainer(gitlab_image)
        .with_name(container_name("gitlab"))
        .waiting_for(ExecWaitStrategy(["test", "-f", "/var/opt/gitlab/backups/.profile"]))
    )
    container.start()

    try:
        yield container
    finally:
        container.stop()


def gitlab_app(make_app: AppFactory, storage: Path, container: DockerContainer) -> App:
    return make_app(
        {
            "container_types": {"gitlab": {"storage_path": str(storage)}},
            "containers": [{"name": container.get_wrapped_container().name, "type": "gitlab"}],
        }
    )


def test_backup_copies_the_config_and_the_data(
    make_app: AppFactory,
    tmp_path: Path,
    gitlab_container: DockerContainer,
) -> None:
    app = gitlab_app(make_app, tmp_path / "gitlab", gitlab_container)

    assert GitLab(app).backup()

    backup_path = Path(app.generate_backup_path(str(tmp_path / "gitlab")))

    assert len(list((backup_path / "config_backup").glob("gitlab_config_*.tar"))) == 1
    assert len(list((backup_path / "backups").glob("*_gitlab_backup.tar"))) == 1


def test_backup_leaves_the_hidden_files_of_the_backups_folder_behind(
    make_app: AppFactory,
    tmp_path: Path,
    gitlab_container: DockerContainer,
) -> None:
    app = gitlab_app(make_app, tmp_path / "gitlab", gitlab_container)

    assert GitLab(app).backup()

    backup_path = Path(app.generate_backup_path(str(tmp_path / "gitlab")))

    assert sorted(entry.name for entry in (backup_path / "backups").iterdir() if entry.name in HIDDEN_FILES) == []


def test_backup_clears_the_archives_left_inside_the_container(
    make_app: AppFactory,
    tmp_path: Path,
    gitlab_container: DockerContainer,
) -> None:
    app = gitlab_app(make_app, tmp_path / "gitlab", gitlab_container)

    assert GitLab(app).backup()

    assert run_in_container(gitlab_container, "ls -A /var/opt/gitlab/backups").split() == sorted(HIDDEN_FILES)
    assert run_in_container(gitlab_container, "ls -A /etc/gitlab/config_backup") == ""


def test_backup_gives_the_copied_files_readable_permissions(
    make_app: AppFactory,
    tmp_path: Path,
    gitlab_container: DockerContainer,
) -> None:
    app = gitlab_app(make_app, tmp_path / "gitlab", gitlab_container)

    assert GitLab(app).backup()

    backup_path = Path(app.generate_backup_path(str(tmp_path / "gitlab")))
    archive = next((backup_path / "backups").glob("*_gitlab_backup.tar"))

    assert stat.S_IMODE(archive.stat().st_mode) == 0o644
    assert stat.S_IMODE((backup_path / "backups").stat().st_mode) == 0o775


def test_backup_fails_when_the_data_backup_fails(
    make_app: AppFactory,
    tmp_path: Path,
    gitlab_container: DockerContainer,
) -> None:
    run_in_container(gitlab_container, "touch /etc/gitlab/fail-data")
    app = gitlab_app(make_app, tmp_path / "gitlab", gitlab_container)

    assert not GitLab(app).backup()

    backup_path = Path(app.generate_backup_path(str(tmp_path / "gitlab")))

    assert len(list((backup_path / "config_backup").glob("gitlab_config_*.tar"))) == 1
    assert not (backup_path / "backups").exists()


def test_backup_fails_when_the_config_backup_fails(
    make_app: AppFactory,
    tmp_path: Path,
    gitlab_container: DockerContainer,
) -> None:
    run_in_container(gitlab_container, "touch /etc/gitlab/fail-config")
    app = gitlab_app(make_app, tmp_path / "gitlab", gitlab_container)

    assert not GitLab(app).backup()

    backup_path = Path(app.generate_backup_path(str(tmp_path / "gitlab")))

    assert not (backup_path / "config_backup").exists()
    assert len(list((backup_path / "backups").glob("*_gitlab_backup.tar"))) == 1


def test_backup_is_disabled_without_a_gitlab_container(make_app: AppFactory, tmp_path: Path) -> None:
    app = make_app({"container_types": {"gitlab": {"storage_path": str(tmp_path / "gitlab")}}})
    backupper = GitLab(app)

    assert backupper.is_backup_disabled()
    assert backupper.backup()
    assert not (tmp_path / "gitlab").exists()
