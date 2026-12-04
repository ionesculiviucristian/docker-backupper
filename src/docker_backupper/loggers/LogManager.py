import logging

from docker_backupper.loggers.FileLogger import FileLogger
from docker_backupper.typehints import TypeConfig


class LogManager:
    config: TypeConfig
    file_logger: FileLogger
    has_errors: bool

    def __init__(self, config: TypeConfig) -> None:
        self.config = config
        self.file_logger = FileLogger(self.config)
        self.has_errors = False

    def log(self, message: str, level: int) -> None:
        if level >= logging.ERROR:
            self.has_errors = True

        self.file_logger.log(message, level)

    def info(self, message: str) -> None:
        self.log(message, logging.INFO)

    def warning(self, message: str) -> None:
        self.log(message, logging.WARNING)

    def error(self, message: str) -> None:
        self.log(message, logging.ERROR)

    def exception(self, message: str) -> None:
        self.has_errors = True

        self.file_logger.exception(message)

    def debug(self, message: str) -> None:
        self.log(message, logging.DEBUG)
