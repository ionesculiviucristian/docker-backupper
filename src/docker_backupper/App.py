import shlex
import socket
import subprocess
import time
import traceback
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path

import requests

from docker_backupper.config import REQUEST_TIMEOUT_SECONDS, config
from docker_backupper.datetimes import local_now
from docker_backupper.loggers.LogManager import LogManager
from docker_backupper.notifiers.NotifyManager import NotifyManager
from docker_backupper.typehints import TypeConfig

COMMAND_NOT_EXECUTED_CODE = 127


class App:
    backup_prefix: str
    config: TypeConfig

    def __init__(self) -> None:
        self.backup_prefix = f"{int(time.time())}_{local_now().strftime('%Y_%m_%d')}"
        self.config = config

    @cached_property
    def log_manager(self) -> LogManager:
        return LogManager(self.config)

    @cached_property
    def notify_manager(self) -> NotifyManager:
        return NotifyManager(
            self.config,
            self.log_manager,
            {"get_external_ip": self.get_external_ip},
        )

    @cached_property
    def hostname(self) -> str:
        return self.get_external_ip()[0]

    @cached_property
    def external_ip(self) -> str:
        return self.get_external_ip()[1]

    def run_command(self, command: Sequence[str]) -> tuple[int, str, str]:
        try:
            result = subprocess.run(command, capture_output=True, check=False)
        except OSError as ex:
            self.log_manager.exception(f"Command `{shlex.join(command)}` could not be executed")

            return COMMAND_NOT_EXECUTED_CODE, "", str(ex)

        stdout = result.stdout.decode("utf-8", errors="ignore").strip()
        stderr = result.stderr.decode("utf-8", errors="ignore").strip()

        self.log_manager.debug(
            f"Command `{shlex.join(command)}` returned `{result.returncode}` code "
            f"with stdout `{stdout}` and stderr `{stderr}`"
        )

        return result.returncode, stdout, stderr

    def get_external_ip(self) -> tuple[str, str]:
        return self.__host_info

    @cached_property
    def __host_info(self) -> tuple[str, str]:
        hostname = socket.gethostname()

        try:
            response = requests.get(
                "https://api.ipify.org?format=json",
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            response.raise_for_status()

            return hostname, response.json()["ip"]
        except requests.RequestException as ex:
            self.log_manager.warning(f"Unable to obtain external IP: {ex!s}")

            return hostname, socket.gethostbyname(hostname)

    def generate_backup_path(self, path: str) -> str:
        return f"{Path(path).expanduser()}/{local_now().strftime('%Y-%m-%d')}"

    def get_backup_file_paths(self, path: str) -> list[str]:
        backup_file_paths: list[str] = []

        backup_path = Path(self.generate_backup_path(path))

        if backup_path.is_dir():
            backup_file_paths = [str(file_path) for file_path in backup_path.rglob("*") if file_path.is_file()]

        return backup_file_paths

    @staticmethod
    def get_current_datetime() -> str:
        return local_now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def get_exception_trace(ex: Exception) -> str:
        return "".join(traceback.format_exception(type(ex), ex, ex.__traceback__))


app = App()
