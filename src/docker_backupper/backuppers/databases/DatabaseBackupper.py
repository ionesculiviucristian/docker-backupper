from abc import abstractmethod

from docker.models.containers import Container

from docker_backupper.backuppers.ContainerBackupper import ContainerBackupper
from docker_backupper.typehints import TypeConfigContainer


class DatabaseBackupper[T: TypeConfigContainer](ContainerBackupper[T]):
    @abstractmethod
    def _list_databases(self, container: T, docker_container: Container) -> list[str]:
        pass

    @abstractmethod
    def _dump_database(self, container: T, docker_container: Container, database: str, path: str) -> None:
        pass

    def backup(self) -> bool:
        def callback(
            container: T,
            docker_container: Container,
            backup_path: str,
        ) -> bool:
            databases = self._list_databases(container, docker_container)

            if len(databases) == 0:
                self.app.notify_manager.send_warning(
                    f"No databases found in {container['name']} container",
                    padded=True,
                )
                return False

            self.app.notify_manager.send_info(
                f"Found {len(databases)} databases in {container['name']} container",
                padded=True,
            )

            has_errors = False

            for database in databases:
                try:
                    self._dump_database(container, docker_container, database, backup_path)
                    self.app.notify_manager.send_success(
                        f"{database}: backed up successfully",
                        padded=True,
                    )
                except Exception as ex:
                    has_errors = True
                    self.app.notify_manager.send_error(
                        f"{database}: {self.app.get_exception_trace(ex)}",
                        padded=True,
                    )

            return has_errors

        return self.backup_service(callback)
