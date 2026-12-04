import smtplib
from email.message import EmailMessage
from pathlib import Path

from docker_backupper.notifiers.Notifier import Notifier
from docker_backupper.typehints import TypeConfigNotifierEmail


class Email(Notifier[TypeConfigNotifierEmail]):
    def send_log_file(self, path: str, /) -> bool:
        log_path = Path(path)

        try:
            message = self.__build_message("Backup log")
            message.set_content(f"Log file attached: {log_path.name}")
            message.add_attachment(
                log_path.read_bytes(),
                maintype="text",
                subtype="plain",
                filename=log_path.name,
            )

        except OSError:
            self.log_manager.exception(f"Unable to read {path} log file")
            return False

        else:
            return self.__send(message)

    def send_message(self, message: str) -> bool:
        email_message = self.__build_message("Backup errors")
        email_message.set_content(message)

        return self.__send(email_message)

    def __build_message(self, subject: str) -> EmailMessage:
        hostname, external_ip = self.helpers["get_external_ip"]()

        message = EmailMessage()
        message["Subject"] = f"{subject} on {hostname} {external_ip}"
        message["From"] = self.config["from_"]
        message["To"] = ", ".join(self.config["recipients"])

        return message

    def __send(self, message: EmailMessage) -> bool:
        try:
            with smtplib.SMTP_SSL(
                self.config["smtp"]["host"],
                self.config["smtp"]["port"],
            ) as smtp:
                smtp.login(
                    self.config["smtp"]["username"],
                    self.config["smtp"]["password"],
                )
                smtp.send_message(message)
        except Exception:
            self.log_manager.exception("Unable to send email")
            return False
        else:
            return True
