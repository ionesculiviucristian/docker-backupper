from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import TypedDict

from docker_backupper.loggers.LogManager import LogManager


class TypeConstructorHelpersParam(TypedDict):
    get_external_ip: Callable[[], tuple[str, str]]


class Notifier[TypeConfigNotifier](ABC):
    config: TypeConfigNotifier
    log_manager: LogManager

    def __init__(
        self,
        config: TypeConfigNotifier,
        log_manager: LogManager,
        helpers: TypeConstructorHelpersParam,
    ) -> None:
        self.config = config
        self.log_manager = log_manager
        self.helpers = helpers

    @abstractmethod
    def send_log_file(self, path: str, /) -> bool:
        pass

    @abstractmethod
    def send_message(self, message: str) -> bool:
        pass
