import socket
from ftplib import error_perm
from pathlib import Path, PurePosixPath

from fsspec.implementations.ftp import FTPFileSystem
from tqdm import tqdm

from docker_backupper.mirrors.Mirror import Mirror
from docker_backupper.models import FTPMirrorConfig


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
            timeout=600,
        )

        self.__keep_connection_alive()

        self.app.log_manager.info(f"Established connection to FTP mirror at {self.config.host}")

    def list_items(self, path: str) -> list[str]:
        return [name for name, _ in self.__list_entries(path)]

    def remove_path_items(self, path: str) -> None:
        for name, is_directory in self.__list_entries(path):
            item = f"{path}/{name}"

            if is_directory:
                self.remove_path_items(item)
            else:
                self.client.ftp.delete(item)

        self.client.ftp.rmd(path)

        self.client.invalidate_cache(path)
        self.client.invalidate_cache(str(PurePosixPath(path).parent))

    def transfer(self, source: str, destination: str) -> bool:
        destination = self.app.generate_backup_path(f"{self.config.storage_path}/{destination}")

        if not self.__create_destination_path(destination):
            self.app.notify_manager.send_error(f"Unable to create destination path at {destination}")
            return False

        destination = f"{destination}/{Path(source).name}"

        if self.__transfer_file(source, destination):
            self.app.notify_manager.send_success(f"Transferred {source} to {destination}", padded=True)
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
            ("TCP_KEEPIDLE", 60),
            ("TCP_KEEPINTVL", 30),
            ("TCP_KEEPCNT", 5),
        ):
            if hasattr(socket, option):
                sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), value)

    def __list_entries(self, path: str) -> list[tuple[str, bool]]:
        field_count = 9
        lines = self.__list_lines(path)
        entries: list[tuple[str, bool]] = []

        for line in lines:
            fields = line.split(maxsplit=field_count - 1)

            if len(fields) < field_count:
                continue

            mode, name = fields[0], fields[-1]

            if mode.startswith("l"):
                name = name.split(" -> ")[0]

            if name in (".", ".."):
                continue

            entries.append((name, mode.startswith("d")))

        return entries

    def __list_lines(self, path: str) -> list[str]:
        lines: list[str] = []

        try:
            self.client.ftp.retrlines(f"LIST -a {path}", lines.append)
        except error_perm:
            lines.clear()
            self.client.ftp.retrlines(f"LIST {path}", lines.append)

        return lines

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
                    1024 * 1024,
                    callback=lambda block: progress.update(len(block)),
                )
        except Exception:
            self.app.log_manager.exception(f"Unable to transfer {source} to {destination}")
            return False

        self.client.invalidate_cache(str(PurePosixPath(destination).parent))

        return True
