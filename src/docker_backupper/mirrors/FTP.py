import socket
from pathlib import Path, PurePosixPath

from fsspec.implementations.ftp import FTPFileSystem
from tqdm import tqdm

from docker_backupper.mirrors.Mirror import Mirror
from docker_backupper.models import FTPMirrorConfig

BLOCK_SIZE_BYTES = 1024 * 1024
KEEPALIVE_IDLE_SECONDS = 60
KEEPALIVE_INTERVAL_SECONDS = 30
KEEPALIVE_PROBE_COUNT = 5
TIMEOUT_SECONDS = 600


class FTP(Mirror[FTPMirrorConfig]):
    client: FTPFileSystem

    @property
    def name(self) -> str:
        return "FTP"

    def connect(self) -> None:
        self.client = FTPFileSystem(
            self.config.host,
            int(self.config.config.port),
            self.config.config.username,
            self.config.config.password,
            timeout=TIMEOUT_SECONDS,
        )

        self.__keep_connection_alive()

        self.app.log_manager.info(f"Established connection to FTP mirror at {self.config.host}")

    def list_items(self, path: str) -> list[str]:
        return [Path(item).name for item in self.client.ls(path, detail=False)]

    def remove_path_items(self, path: str) -> None:
        self.client.rm(path, recursive=True)

    def transfer(self, source: str, destination: str) -> bool:
        destination = self.app.generate_backup_path(f"{self.config.storage_path}/{destination}")

        if not self.__create_destination_path(destination):
            self.app.notify_manager.send_error(f"Unable to create destination path at {destination}")
            return False

        destination = f"{destination}/{Path(source).name}"

        if self.__transfer_file(source, destination):
            self.app.notify_manager.send_success(f"Transferred {source} to {destination}")
            return True

        self.app.notify_manager.send_error(f"Unable to transfer {source} to {destination}")

        return False

    def quit(self) -> None:
        self.client.ftp.quit()

    def __keep_connection_alive(self) -> None:
        sock = self.client.ftp.sock

        if sock is None:
            return

        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)

        for option, value in (
            ("TCP_KEEPIDLE", KEEPALIVE_IDLE_SECONDS),
            ("TCP_KEEPINTVL", KEEPALIVE_INTERVAL_SECONDS),
            ("TCP_KEEPCNT", KEEPALIVE_PROBE_COUNT),
        ):
            if hasattr(socket, option):
                sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), value)

    def __create_destination_path(self, path: str) -> bool:
        try:
            self.client.makedirs(path, exist_ok=True)
        except Exception:
            self.app.log_manager.exception(f"Unable to create {path} on FTP mirror")
            return False

        return True

    def __transfer_file(self, source: str, destination: str) -> bool:
        source_path = Path(source)

        try:
            with (
                source_path.open("rb") as stream,
                tqdm(
                    unit="B",
                    unit_scale=True,
                    leave=False,
                    miniters=1,
                    desc=f"Transferring {source}...",
                    total=source_path.stat().st_size,
                ) as progress,
            ):
                self.client.ftp.storbinary(
                    f"STOR {destination}",
                    stream,
                    BLOCK_SIZE_BYTES,
                    callback=lambda block: progress.update(len(block)),
                )
        except Exception:
            self.app.log_manager.exception(f"Unable to transfer {source} to {destination}")
            return False

        self.client.invalidate_cache(str(PurePosixPath(destination).parent))

        return True
