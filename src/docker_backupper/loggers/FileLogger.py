import logging
from pathlib import Path

from docker_backupper.datetimes import local_now
from docker_backupper.loggers.Logger import Logger
from docker_backupper.typehints import TypeConfig


class FileLogger(Logger):
    log_path: str
    logger: logging.Logger

    def __init__(self, config: TypeConfig) -> None:
        super().__init__(config)
        self.log_path = str(Path(self.config["logs"]["path"]) / f"log_{local_now().strftime('%Y-%m-%d_%H-%M-%S')}.log")
        self.logger = logging.getLogger(f"{__name__}.{self.log_path}")
        self.logger.setLevel(logging.DEBUG)
        self.logger.propagate = False

        for handler in list(self.logger.handlers):
            self.logger.removeHandler(handler)
            handler.close()

        formatter = logging.Formatter(
            "%(asctime)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = logging.FileHandler(self.log_path)
        file_handler.setFormatter(formatter)
        file_handler.setLevel(logging.DEBUG)
        self.logger.addHandler(file_handler)

        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler.setLevel(self.config["logs"]["level"])
        self.logger.addHandler(console_handler)

    def log(self, message: str, level: int = logging.INFO) -> None:
        self.logger.log(level, message)

    def exception(self, message: str) -> None:
        self.logger.exception(message)
