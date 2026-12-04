from abc import ABC, abstractmethod

from docker_backupper.App import App
from docker_backupper.typehints import TypeConfigMirrorBase


class Mirror[TypeConfigMirror: TypeConfigMirrorBase](ABC):
    app: App
    config: TypeConfigMirror

    def __init__(self, app: App, config: TypeConfigMirror) -> None:
        self.app = app
        self.config = config

    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @property
    def host(self) -> str:
        return self.config["host"]

    @abstractmethod
    def connect(self) -> None:
        pass

    @abstractmethod
    def list_items(self, path: str) -> list[str]:
        pass

    @abstractmethod
    def remove_path_items(self, path: str) -> None:
        pass

    @abstractmethod
    def transfer(self, source: str, destination: str) -> bool:
        pass

    def quit(self) -> None:
        return
