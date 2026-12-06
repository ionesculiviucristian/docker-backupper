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


def test_the_channel_gets_the_steps_and_every_problem_but_not_the_single_items(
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

    assert mattermost_server.posted_messages() == [
        "🚀 Backing up GitLab",
        "⚠️ Backing up mounts is disabled",
        "• 🚨 550 Remove directory operation failed",
    ]
    assert "GitLab data: backed up successfully" in Path(app.log_manager.file_logger.log_path).read_text()

    messages = smtp_server.messages()

    assert len(messages) == 1
    assert messages[0].get_content().strip() == "• 🚨 550 Remove directory operation failed"


def test_the_report_posts_what_the_run_counted(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
    smtp_server: SMTPServer,
) -> None:
    mattermost_server.seed()
    app = make_app({})
    manager = notify_manager(app, both_notifiers(mattermost_server, smtp_server))

    manager.send_success("shop: backed up successfully", padded=True)
    manager.send_success("orders: backed up successfully", padded=True)
    manager.send_error("Unable to transfer the GitLab archive", padded=True)
    manager.send_warning("Backing up mounts is disabled", padded=True)
    manager.send_report()

    assert "📊 2 succeeded, 1 failed, 1 warned" in mattermost_server.posted_messages()


def test_the_report_leaves_out_the_summary_when_the_run_counted_nothing(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
    smtp_server: SMTPServer,
) -> None:
    mattermost_server.seed()
    app = make_app({})
    manager = notify_manager(app, both_notifiers(mattermost_server, smtp_server))

    manager.send_time("Started clearing Mattermost messages")
    manager.send_info("Deleted 66 and failed 0")
    manager.send_report()

    assert mattermost_server.posted_messages() == [
        "🕒 Started clearing Mattermost messages",
        "ℹ️ Deleted 66 and failed 0",
    ]
    assert [entry["path"] for entry in mattermost_server.recorded()] == [
        "/api/v4/posts",
        "/api/v4/posts",
        "/api/v4/files",
        "/api/v4/posts",
    ]


def test_the_log_file_goes_out_by_mail_only_after_an_error(
    make_app: AppFactory,
    mattermost_server: MattermostServer,
    smtp_server: SMTPServer,
) -> None:
    mattermost_server.seed()
    app = make_app({})
    manager = notify_manager(app, both_notifiers(mattermost_server, smtp_server))

    manager.send_success("GitLab data: backed up successfully", padded=True)
    manager.send_report()

    assert [entry["path"] for entry in mattermost_server.recorded()] == [
        "/api/v4/posts",
        "/api/v4/files",
        "/api/v4/posts",
    ]
    assert smtp_server.messages() == []

    manager.send_error("550 Remove directory operation failed")
    manager.send_report()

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
    manager.send_report()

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
