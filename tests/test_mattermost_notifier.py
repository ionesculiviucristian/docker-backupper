import json
import time
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner, Result

from docker_backupper.App import App
from docker_backupper.main import cli
from docker_backupper.models import Config
from tests.conftest import AppFactory, MattermostServer, use_global_config

DAY_MILLISECONDS = 24 * 60 * 60 * 1000


def mattermost_app(make_app: AppFactory, server: MattermostServer) -> App:
    return make_app({"notifiers": {"mattermost": server.notifier_config()}})


def log_contents(logs_path: Path) -> str:
    return "\n".join(path.read_text() for path in logs_path.glob("*.log"))


def run_clear_command(
    server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    clear_channels: list[str] | None = None,
    container: str = "",
) -> Result:
    use_global_config(
        monkeypatch,
        Config.model_validate(
            {
                "logs": {"level": "DEBUG", "path": str(tmp_path)},
                "notifiers": {"mattermost": server.notifier_config(clear_channels=clear_channels, container=container)},
            }
        ),
    )

    return CliRunner().invoke(cli, ["clear-mattermost-messages"])


def bot_post(create_at: int) -> dict[str, Any]:
    return {"create_at": create_at, "props": {"from_bot": "true"}}


def expired_pages(count: int) -> list[dict[str, dict[str, Any]]]:
    create_at = int(time.time() * 1000) - 10 * DAY_MILLISECONDS

    return [{f"old-{number}": bot_post(create_at) for number in range(count)}, {}]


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


def test_the_clear_command_purges_only_the_posts_past_the_retention_window(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = int(time.time() * 1000)
    mattermost_server.seed(
        [
            {
                "old-1": bot_post(now - 10 * DAY_MILLISECONDS),
                "fresh-1": bot_post(now - DAY_MILLISECONDS),
            },
            {"old-2": bot_post(now - 5 * DAY_MILLISECONDS)},
            {},
        ]
    )

    result = run_clear_command(mattermost_server, tmp_path, monkeypatch, container=mattermost_server.name)

    assert result.exit_code == 0
    assert mattermost_server.purge_calls() == ["--local post delete --permanent --confirm old-1 old-2"]
    assert "ℹ️ Deleted 2 and failed 0" in mattermost_server.posted_messages()


def test_the_clear_command_reads_every_page_until_an_empty_one(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mattermost_server.seed(expired_pages(1))

    run_clear_command(mattermost_server, tmp_path, monkeypatch, container=mattermost_server.name)

    pages = [entry["path"] for entry in mattermost_server.recorded() if entry["method"] == "GET"]

    assert pages == ["/api/v4/channels/backups/posts", "/api/v4/channels/backups/posts"]


def test_the_clear_command_reports_a_refusing_server(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mattermost_server.seed(fail=True)

    run_clear_command(mattermost_server, tmp_path, monkeypatch, container=mattermost_server.name)

    assert mattermost_server.purge_calls() == []
    assert "Unable to clear the posts of channel backups" in log_contents(tmp_path)
    assert "🚨 Unable to read the posts of channel backups" in mattermost_server.posted_messages()


def test_the_clear_command_purges_in_batches(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mattermost_server.seed(expired_pages(250))

    run_clear_command(mattermost_server, tmp_path, monkeypatch, container=mattermost_server.name)

    calls = mattermost_server.purge_calls()
    purged = [post_id for call in calls for post_id in call.split()[5:]]

    assert [len(call.split()[5:]) for call in calls] == [200, 50]
    assert sorted(purged) == sorted(f"old-{number}" for number in range(250))
    assert "ℹ️ Deleted 250 and failed 0" in mattermost_server.posted_messages()


def test_the_clear_command_reports_a_container_that_refuses_to_purge(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mattermost_server.seed(expired_pages(1))
    mattermost_server.refuse_purges()

    run_clear_command(mattermost_server, tmp_path, monkeypatch, container=mattermost_server.name)

    assert mattermost_server.purge_calls() == []
    assert "ℹ️ Deleted 0 and failed 1" in mattermost_server.posted_messages()
    assert "unable to reach the server" in log_contents(tmp_path)


def test_the_clear_command_deletes_nothing_when_the_container_is_not_running(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mattermost_server.seed(expired_pages(1))

    run_clear_command(mattermost_server, tmp_path, monkeypatch, container="backupper-test-mattermost-missing")

    assert mattermost_server.purge_calls() == []
    assert [entry for entry in mattermost_server.recorded() if entry["method"] == "DELETE"] == []
    assert (
        "🚨 Mattermost container backupper-test-mattermost-missing is not running"
        in mattermost_server.posted_messages()
    )


def test_the_clear_command_deletes_nothing_without_a_configured_container(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mattermost_server.seed(expired_pages(1))

    run_clear_command(mattermost_server, tmp_path, monkeypatch)

    assert mattermost_server.purge_calls() == []
    assert [entry for entry in mattermost_server.recorded() if entry["method"] == "DELETE"] == []
    assert (
        "🚨 No Mattermost container configured, cannot delete posts permanently" in mattermost_server.posted_messages()
    )


def test_the_clear_command_purges_every_configured_channel(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_at = int(time.time() * 1000) - 10 * DAY_MILLISECONDS
    mattermost_server.seed(
        {
            "backups": [{"old-backups": bot_post(create_at)}, {}],
            "scrappers": [{"old-scrappers": bot_post(create_at)}, {}],
        }
    )

    run_clear_command(
        mattermost_server,
        tmp_path,
        monkeypatch,
        clear_channels=["backups", "scrappers"],
        container=mattermost_server.name,
    )

    assert mattermost_server.purge_calls() == [
        "--local post delete --permanent --confirm old-backups",
        "--local post delete --permanent --confirm old-scrappers",
    ]
    assert [entry["path"] for entry in mattermost_server.recorded() if entry["method"] == "GET"] == [
        "/api/v4/channels/backups/posts",
        "/api/v4/channels/backups/posts",
        "/api/v4/channels/scrappers/posts",
        "/api/v4/channels/scrappers/posts",
    ]
    assert "ℹ️ Deleted 2 and failed 0" in mattermost_server.posted_messages()


def test_the_clear_command_leaves_the_posts_of_people_alone(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_at = int(time.time() * 1000) - 10 * DAY_MILLISECONDS
    mattermost_server.seed(
        [
            {
                "from-the-bot": bot_post(create_at),
                "from-a-person": {"create_at": create_at, "props": {"disable_group_highlight": True}},
            },
            {},
        ]
    )

    run_clear_command(mattermost_server, tmp_path, monkeypatch, container=mattermost_server.name)

    assert mattermost_server.purge_calls() == ["--local post delete --permanent --confirm from-the-bot"]
    assert "ℹ️ Deleted 1 and failed 0" in mattermost_server.posted_messages()


def test_the_clear_command_keeps_going_when_one_channel_cannot_be_read(
    mattermost_server: MattermostServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    create_at = int(time.time() * 1000) - 10 * DAY_MILLISECONDS
    mattermost_server.seed({"backups": [{"old-backups": bot_post(create_at)}, {}]})

    run_clear_command(
        mattermost_server,
        tmp_path,
        monkeypatch,
        clear_channels=["private", "backups"],
        container=mattermost_server.name,
    )

    assert mattermost_server.purge_calls() == ["--local post delete --permanent --confirm old-backups"]
    assert "🚨 Unable to read the posts of channel private" in mattermost_server.posted_messages()
    assert "ℹ️ Deleted 1 and failed 0" in mattermost_server.posted_messages()
