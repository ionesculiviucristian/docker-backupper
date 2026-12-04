from abc import abstractmethod

from docker_backupper.backuppers.Backupper import Backupper, BackupperStorageConfig
from docker_backupper.models import ContainerConfig, ContainerTypeName


class ContainerBackupper[T: ContainerConfig](Backupper[T]):
    @property
    @abstractmethod
    def _type(self) -> ContainerTypeName:
        pass

    @property
    def config(self) -> BackupperStorageConfig:
        return BackupperStorageConfig(
            local_storage_path=self.app.config.container_types[self._type].storage_path,
            mirror_storage_path=self._type,
        )
