import json
from pathlib import Path

from docker_backupper.App import App
from docker_backupper.models import Config
from docker_backupper.notifiers.NotifyManager import NotifyManager
from tests.conftest import AppFactory, MattermostServer, SMTPServer, host_info


def notify_manager(app: App, config: dict[str, object]) -> NotifyManager:
    return NotifyManager(Config.model_validate(config), app.log_manager, {"get_external_ip": host_info})


def both_notifiers(mattermost_server: MattermostServer, smtp_server: SMTPServer) -> dict[str, object]:
    return {
        "notifiers": {
            "mattermost": mattermost_server.notifier_config(),
            "email": smtp_server.notifier_config(),
        }
    }


def posted_messages(mattermost_server: MattermostServer) -> list[str]:
    return [
        json.loads(entry["body"])["message"]
        for entry in mattermost_server.recorded()
        if entry["path"] == "/api/v4/posts" and "message" in entry["body"]
    ]


def test_mattermost_receives_every_notification_and_email_only_the_errors(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
    smtp_server: SMTPServer,
) -> None:
    mattermost_server.seed()
    app = make_app({})
    manager = notify_manager(app, both_notifiers(mattermost_server, smtp_server))

    manager.send_action("Backing up GitLab")
    manager.send_success("GitLab data: backed up successfully", padded=True)
    manager.send_warning("Backing up mounts is disabled")
    manager.send_error("550 Remove directory operation failed", padded=True)

    assert posted_messages(mattermost_server) == [
        "🚀 Backing up GitLab",
        "• ✅ GitLab data: backed up successfully",
        "⚠️ Backing up mounts is disabled",
        "• 🚨 550 Remove directory operation failed",
    ]

    messages = smtp_server.messages()

    assert len(messages) == 1
    assert messages[0].get_content().strip() == "• 🚨 550 Remove directory operation failed"


def test_the_log_file_goes_out_by_mail_only_after_an_error(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
    smtp_server: SMTPServer,
) -> None:
    mattermost_server.seed()
    app = make_app({})
    manager = notify_manager(app, both_notifiers(mattermost_server, smtp_server))

    manager.send_success("GitLab data: backed up successfully")
    manager.send_log_file()

    assert [entry["path"] for entry in mattermost_server.recorded()] == [
        "/api/v4/posts",
        "/api/v4/files",
        "/api/v4/posts",
    ]
    assert smtp_server.messages() == []

    manager.send_error("550 Remove directory operation failed")
    manager.send_log_file()

    assert [message["Subject"] for message in smtp_server.messages()] == [
        "Backup errors on backupper-test 203.0.113.7",
        "Backup log on backupper-test 203.0.113.7",
    ]


def test_an_inactive_notifier_is_left_alone(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
    smtp_server: SMTPServer,
) -> None:
    mattermost_server.seed()
    app = make_app({})
    manager = notify_manager(
        app,
        {
            "notifiers": {
                "mattermost": {**mattermost_server.notifier_config(), "active": False},
                "email": smtp_server.notifier_config(),
            }
        },
    )

    manager.send_error("550 Remove directory operation failed")
    manager.send_log_file()

    assert mattermost_server.recorded() == []
    assert len(smtp_server.messages()) == 2


def test_a_notification_is_written_to_the_log_whatever_the_notifiers_are(make_app: AppFactory) -> None:
    app = make_app({})
    manager = notify_manager(app, {})

    manager.send_info("No backups older than 7 days found")
    manager.send_error("550 Remove directory operation failed")

    contents = Path(app.log_manager.file_logger.log_path).read_text()

    assert app.log_manager.has_errors
    assert "No backups older than 7 days found" in contents
    assert "550 Remove directory operation failed" in contents
