from abc import abstractmethod

from docker_backupper.backuppers.Backupper import Backupper, TypeBackupperConfigProperty
from docker_backupper.typehints import TypeConfigContainer, TypeConfigContainerTypeName


class ContainerBackupper[T: TypeConfigContainer](Backupper[T]):
    @property
    @abstractmethod
    def _type(self) -> TypeConfigContainerTypeName:
        pass

    @property
    def config(self) -> TypeBackupperConfigProperty:
        return {
            "local_storage_path": self.app.config["container_types"][self._type]["storage_path"],
            "mirror_storage_path": self._type,
        }
