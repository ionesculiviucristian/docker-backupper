from docker_backupper.App import App
from docker_backupper.cleaners.Cleaner import Cleaner
from docker_backupper.mirrors.FTP import FTP
from docker_backupper.typehints import TypeConfigMirrorFTP


class FTPCleaner(Cleaner[TypeConfigMirrorFTP]):
    ftp: FTP

    def __init__(self, app: App, config: TypeConfigMirrorFTP) -> None:
        super().__init__(app, config)
        self.ftp = FTP(self.app, self.config)
        self.ftp.connect()

    @property
    def subject(self) -> str:
        return "FTP"

    def _list_folders(self, path: str) -> list[str]:
        return self.ftp.list_items(path)

    def _remove_folder(self, path: str) -> None:
        self.ftp.remove_path_items(path)
