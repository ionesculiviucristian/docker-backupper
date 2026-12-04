from abc import ABC, abstractmethod

from docker_backupper.models import Config


class Logger(ABC):
    config: Config

    def __init__(self, config: Config) -> None:
        self.config = config

    @abstractmethod
    def log(self, message: str, level: int) -> None:
        pass

    @abstractmethod
    def exception(self, message: str) -> None:
        pass
