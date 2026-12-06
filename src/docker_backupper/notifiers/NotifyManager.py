import logging
from collections import Counter
from typing import Literal

from docker_backupper.loggers.LogManager import LogManager
from docker_backupper.models import Config
from docker_backupper.notifiers.Email import Email
from docker_backupper.notifiers.Mattermost import Mattermost
from docker_backupper.notifiers.Notifier import TypeConstructorHelpersParam

type TypeNotificationKind = Literal[
    "action", "cleanup", "connect", "error", "info", "success", "summary", "time", "warning"
]

NOTIFICATIONS: dict[TypeNotificationKind, tuple[str, int]] = {
    "action": ("🚀", logging.INFO),
    "cleanup": ("🧹", logging.INFO),
    "connect": ("🌍", logging.INFO),
    "error": ("🚨", logging.ERROR),
    "info": ("ℹ️", logging.INFO),
    "success": ("✅", logging.INFO),
    "summary": ("📊", logging.INFO),
    "time": ("🕒", logging.INFO),
    "warning": ("⚠️", logging.WARNING),
}


class NotifyManager:
    padding_symbol: str = "• "
    always_sent_kinds: frozenset[TypeNotificationKind] = frozenset({"error", "warning"})

    counts: Counter[TypeNotificationKind]

    config: Config
    log_manager: LogManager
    helpers: TypeConstructorHelpersParam

    email: Email
    mattermost: Mattermost

    def __init__(
        self,
        config: Config,
        log_manager: LogManager,
        helpers: TypeConstructorHelpersParam,
    ) -> None:
        self.config = config
        self.counts = Counter()
        self.helpers = helpers
        self.log_manager = log_manager

        self.email = Email(self.config.notifiers.email, self.log_manager, self.helpers)
        self.mattermost = Mattermost(
            self.config.notifiers.mattermost,
            self.log_manager,
            self.helpers,
        )

    def send_action(self, message: str, *, padded: bool = False) -> None:
        self.__notify("action", message, padded=padded)

    def send_cleanup(self, message: str, *, padded: bool = False) -> None:
        self.__notify("cleanup", message, padded=padded)

    def send_connect(self, message: str, *, padded: bool = False) -> None:
        self.__notify("connect", message, padded=padded)

    def send_error(self, message: str, *, padded: bool = False) -> None:
        self.__notify("error", message, padded=padded)

    def send_info(self, message: str, *, padded: bool = False) -> None:
        self.__notify("info", message, padded=padded)

    def send_success(self, message: str, *, padded: bool = False) -> None:
        self.__notify("success", message, padded=padded)

    def send_time(self, message: str, *, padded: bool = False) -> None:
        self.__notify("time", message, padded=padded)

    def send_warning(self, message: str, *, padded: bool = False) -> None:
        self.__notify("warning", message, padded=padded)

    def send_report(self) -> None:
        summary = self.__count_summary()

        if summary:
            self.__notify("summary", summary, padded=False)

        if self.config.notifiers.mattermost.active:
            self.mattermost.send_log_file(self.log_manager.file_logger.log_path)
        if self.config.notifiers.email.active and self.log_manager.has_errors:
            self.email.send_log_file(self.log_manager.file_logger.log_path)

    def __count_summary(self) -> str:
        if not self.counts["error"] + self.counts["success"] + self.counts["warning"]:
            return ""

        parts = [f"{self.counts['success']} succeeded"]

        if self.counts["error"]:
            parts.append(f"{self.counts['error']} failed")
        if self.counts["warning"]:
            parts.append(f"{self.counts['warning']} warned")

        return ", ".join(parts)

    def __notify(self, kind: TypeNotificationKind, message: str, *, padded: bool) -> None:
        symbol, log_level = NOTIFICATIONS[kind]

        self.counts[kind] += 1
        self.log_manager.log(message, log_level)

        if padded and kind not in self.always_sent_kinds:
            return

        self.__send(f"{self.padding_symbol if padded else ''}{symbol} {message}", log_level)

    def __send(self, message: str, log_level: int = logging.NOTSET) -> None:
        if self.config.notifiers.mattermost.active:
            self.mattermost.send_message(message)
        if self.config.notifiers.email.active and log_level == logging.ERROR:
            self.email.send_message(message)
