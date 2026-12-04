from abc import ABC, abstractmethod

from docker_backupper.typehints import TypeConfig


class Logger(ABC):
    config: TypeConfig

    def __init__(self, config: TypeConfig) -> None:
        self.config = config

    @abstractmethod
    def log(self, message: str, level: int) -> None:
        pass

    @abstractmethod
    def exception(self, message: str) -> None:
        pass
