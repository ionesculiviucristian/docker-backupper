from docker_backupper.App import App
from docker_backupper.cleaners.Cleaner import Cleaner
from docker_backupper.mirrors.RSync import RSync
from docker_backupper.typehints import TypeConfigMirrorRSync


class RSyncCleaner(Cleaner[TypeConfigMirrorRSync]):
    rsync: RSync

    def __init__(self, app: App, config: TypeConfigMirrorRSync) -> None:
        super().__init__(app, config)
        self.rsync = RSync(self.app, self.config)

    @property
    def subject(self) -> str:
        return "RSync"

    def _list_folders(self, path: str) -> list[str]:
        return self.rsync.list_items(path)

    def _remove_folder(self, path: str) -> None:
        self.rsync.remove_path_items(path)
