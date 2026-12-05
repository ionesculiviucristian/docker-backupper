import logging
from pathlib import Path

import pytest

from docker_backupper.loggers.FileLogger import FileLogger
from docker_backupper.loggers.LogManager import LogManager
from docker_backupper.models import Config


def fail() -> None:
    error = RuntimeError("transfer timed out")

    raise error


@pytest.fixture
def config(tmp_path: Path) -> Config:
    return Config.model_validate({"logs": {"level": "INFO", "path": str(tmp_path)}})


def test_the_file_handler_drops_records_below_the_configured_level(config: Config) -> None:
    logger = FileLogger(config)

    logger.log("a debug line", logging.DEBUG)
    logger.log("an info line", logging.INFO)

    contents = Path(logger.log_path).read_text()

    assert "a debug line" not in contents
    assert "an info line" in contents


def test_the_file_handler_keeps_debug_records_when_configured_for_them(tmp_path: Path) -> None:
    logger = FileLogger(Config.model_validate({"logs": {"level": "DEBUG", "path": str(tmp_path)}}))

    logger.log("a debug line", logging.DEBUG)

    assert "a debug line" in Path(logger.log_path).read_text()


def test_exception_writes_the_traceback(config: Config) -> None:
    logger = FileLogger(config)

    try:
        fail()
    except RuntimeError:
        logger.exception("Unable to transfer")

    contents = Path(logger.log_path).read_text()

    assert "Unable to transfer" in contents
    assert "RuntimeError: transfer timed out" in contents


def test_the_log_manager_remembers_that_an_error_was_logged(config: Config) -> None:
    log_manager = LogManager(config)

    assert not log_manager.has_errors

    log_manager.warning("a warning line")

    assert not log_manager.has_errors

    log_manager.error("an error line")

    assert log_manager.has_errors


def test_the_log_manager_remembers_an_exception(config: Config) -> None:
    log_manager = LogManager(config)

    try:
        fail()
    except RuntimeError:
        log_manager.exception("Unable to transfer")

    assert log_manager.has_errors
