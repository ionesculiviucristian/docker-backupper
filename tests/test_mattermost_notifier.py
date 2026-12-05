import json
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

from docker_backupper.App import App
from docker_backupper.main import cli
from docker_backupper.models import Config
from tests.conftest import AppFactory, MattermostServer, use_global_config

DAY_MILLISECONDS = 24 * 60 * 60 * 1000


def mattermost_app(make_app: AppFactory, server: MattermostServer, retention_days: int = 3) -> App:
    return make_app({"notifiers": {"mattermost": server.notifier_config(retention_days)}})


def test_send_message_posts_the_text_to_the_channel(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
) -> None:
    mattermost_server.seed()
    app = mattermost_app(make_app, mattermost_server)

    assert app.notify_manager.mattermost.send_message("🚀 Backing up GitLab")

    recorded = mattermost_server.recorded()

    assert len(recorded) == 1
    assert recorded[0]["method"] == "POST"
    assert recorded[0]["path"] == "/api/v4/posts"
    assert recorded[0]["authorization"] == "Bearer mattermost-token"
    assert json.loads(recorded[0]["body"]) == {"channel_id": "backups", "message": "🚀 Backing up GitLab"}


def test_send_message_reports_a_refusing_server(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
) -> None:
    mattermost_server.seed(fail=True)
    app = mattermost_app(make_app, mattermost_server)

    assert not app.notify_manager.mattermost.send_message("🚀 Backing up GitLab")
    assert "Unable to send post" in Path(app.log_manager.file_logger.log_path).read_text()


def test_send_log_file_uploads_the_file_and_posts_it(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
) -> None:
    mattermost_server.seed()
    app = mattermost_app(make_app, mattermost_server)
    app.log_manager.info("Transferred the GitLab archive")
    log_path = app.log_manager.file_logger.log_path

    assert app.notify_manager.mattermost.send_log_file(log_path)

    recorded = mattermost_server.recorded()

    assert [entry["path"] for entry in recorded] == ["/api/v4/files", "/api/v4/posts"]
    assert "report.txt" in recorded[0]["body"]
    assert "Transferred the GitLab archive" in recorded[0]["body"]
    assert json.loads(recorded[1]["body"]) == {"channel_id": "backups", "file_ids": ["file-1"]}


def test_send_log_file_reports_a_missing_file(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
    tmp_path: Path,
) -> None:
    mattermost_server.seed()
    app = mattermost_app(make_app, mattermost_server)

    assert not app.notify_manager.mattermost.send_log_file(str(tmp_path / "missing.log"))
    assert mattermost_server.recorded() == []


def test_clear_messages_deletes_only_the_posts_past_the_retention_window(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
) -> None:
    now = int(time.time() * 1000)
    mattermost_server.seed(
        [
            {
                "old-1": {"create_at": now - 10 * DAY_MILLISECONDS},
                "fresh-1": {"create_at": now - DAY_MILLISECONDS},
            },
            {"old-2": {"create_at": now - 5 * DAY_MILLISECONDS}},
        ]
    )
    app = mattermost_app(make_app, mattermost_server)

    assert app.notify_manager.mattermost.clear_messages() == {"succeeded": 2, "failed": 0}

    deleted = [entry["path"] for entry in mattermost_server.recorded() if entry["method"] == "DELETE"]

    assert sorted(deleted) == ["/api/v4/posts/old-1", "/api/v4/posts/old-2"]


def test_clear_messages_reads_every_page_until_an_empty_one(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
) -> None:
    now = int(time.time() * 1000)
    mattermost_server.seed([{"old-1": {"create_at": now - 10 * DAY_MILLISECONDS}}, {}])
    app = mattermost_app(make_app, mattermost_server)

    app.notify_manager.mattermost.clear_messages()

    pages = [entry["path"] for entry in mattermost_server.recorded() if entry["method"] == "GET"]

    assert pages == ["/api/v4/channels/backups/posts", "/api/v4/channels/backups/posts"]


def test_clear_messages_reports_a_refusing_server(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
) -> None:
    mattermost_server.seed(fail=True)
    app = mattermost_app(make_app, mattermost_server)

    assert app.notify_manager.mattermost.clear_messages() is None
    assert "Unable to get posts" in Path(app.log_manager.file_logger.log_path).read_text()


def test_the_clear_command_deletes_the_expired_posts(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = int(time.time() * 1000)
    mattermost_server.seed([{"old-1": {"create_at": now - 10 * DAY_MILLISECONDS}}, {}])

    use_global_config(
        monkeypatch,
        Config.model_validate(
            {
                "logs": {"level": "DEBUG", "path": str(tmp_path)},
                "notifiers": {"mattermost": mattermost_server.notifier_config()},
            }
        ),
    )

    result = CliRunner().invoke(cli, ["clear-mattermost-messages"])

    assert result.exit_code == 0

    recorded = mattermost_server.recorded()

    assert [entry["path"] for entry in recorded if entry["method"] == "DELETE"] == ["/api/v4/posts/old-1"]
    assert "ℹ️ Deleted 1 and failed 0" in [
        json.loads(entry["body"])["message"]
        for entry in recorded
        if entry["path"] == "/api/v4/posts" and "message" in entry["body"]
    ]
