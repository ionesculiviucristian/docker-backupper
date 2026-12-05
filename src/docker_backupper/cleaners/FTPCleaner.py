from functools import cached_property

from fsspec.implementations.ftp import FTPFileSystem

from docker_backupper.App import App
from docker_backupper.cleaners.FileSystemCleaner import FileSystemCleaner
from docker_backupper.mirrors.FTP import FTP
from docker_backupper.models import FTPMirrorConfig


class FTPCleaner(FileSystemCleaner[FTPMirrorConfig]):
    ftp: FTP

    def __init__(self, app: App, config: FTPMirrorConfig) -> None:
        super().__init__(app, config)
        self.ftp = FTP(self.app, self.config)
        self.ftp.connect()

    @property
    def subject(self) -> str:
        return "FTP"

    @cached_property
    def filesystem(self) -> FTPFileSystem:
        return self.ftp.client

    def _remove_folder(self, path: str) -> None:
        self.ftp.remove_path_items(path)
