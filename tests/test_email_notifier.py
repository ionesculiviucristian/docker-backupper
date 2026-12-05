from pathlib import Path

from docker_backupper.App import App
from docker_backupper.models import Config
from docker_backupper.notifiers.Email import Email
from tests.conftest import HOST_INFO, AppFactory, SMTPServer, host_info


def email_notifier(app: App, server: SMTPServer, *, password: str | None = None) -> Email:
    config = Config.model_validate({"notifiers": {"email": server.notifier_config(password=password)}})

    return Email(config.notifiers.email, app.log_manager, {"get_external_ip": host_info})


def test_send_message_delivers_the_error_to_every_recipient(
    make_app: AppFactory,
    smtp_server: SMTPServer,
) -> None:
    app = make_app({})

    assert email_notifier(app, smtp_server).send_message("🚨 550 Remove directory operation failed")

    messages = smtp_server.messages()

    assert len(messages) == 1
    assert messages[0]["Subject"] == f"Backup errors on {HOST_INFO[0]} {HOST_INFO[1]}"
    assert messages[0]["From"] == "backups@example.com"
    assert messages[0]["To"] == "ops@example.com, admin@example.com"
    assert "550 Remove directory operation failed" in messages[0].get_content()


def test_send_log_file_attaches_the_log(make_app: AppFactory, smtp_server: SMTPServer) -> None:
    app = make_app({})
    app.log_manager.error("550 Remove directory operation failed")
    log_path = Path(app.log_manager.file_logger.log_path)

    assert email_notifier(app, smtp_server).send_log_file(str(log_path))

    message = smtp_server.messages()[0]
    attachments = list(message.iter_attachments())

    assert message["Subject"] == f"Backup log on {HOST_INFO[0]} {HOST_INFO[1]}"
    assert len(attachments) == 1
    assert attachments[0].get_filename() == log_path.name
    assert "550 Remove directory operation failed" in attachments[0].get_content()


def test_send_log_file_reports_a_missing_log(
    make_app: AppFactory,
    smtp_server: SMTPServer,
    tmp_path: Path,
) -> None:
    app = make_app({})

    assert not email_notifier(app, smtp_server).send_log_file(str(tmp_path / "missing.log"))
    assert smtp_server.messages() == []
    assert "Unable to read" in Path(app.log_manager.file_logger.log_path).read_text()


def test_send_message_reports_a_refused_login(make_app: AppFactory, smtp_server: SMTPServer) -> None:
    app = make_app({})

    assert not email_notifier(app, smtp_server, password="wrong").send_message("🚨 an error")
    assert smtp_server.messages() == []
    assert "Unable to send email" in Path(app.log_manager.file_logger.log_path).read_text()
