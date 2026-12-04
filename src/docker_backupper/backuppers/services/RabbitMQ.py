from docker.models.containers import Container

from docker_backupper.backuppers.ContainerBackupper import ContainerBackupper
from docker_backupper.backuppers.Docker import docker
from docker_backupper.typehints import TypeConfigContainerRabbitmq, TypeConfigContainerTypeName


class RabbitMQ(ContainerBackupper[TypeConfigContainerRabbitmq]):
    @property
    def _type(self) -> TypeConfigContainerTypeName:
        return "rabbitmq"

    @property
    def subject(self) -> str:
        return "RabbitMQ data"

    def backup(self) -> bool:
        def callback(
            container: TypeConfigContainerRabbitmq,
            docker_container: Container,
            backup_path: str,
        ) -> bool:
            has_errors = False

            volume = docker.client.api.inspect_volume(container["config"]["volume"])

            docker_container.stop()

            self.app.notify_manager.send_info(
                f"Stopped {container['name']} container",
                padded=True,
            )

            try:
                docker.backup_volume(
                    f"{self.app.backup_prefix}_{container['name']}_{container['config']['volume']}",
                    volume["Mountpoint"],
                    backup_path,
                )

                self.app.notify_manager.send_success(
                    f"{container['name']}/{container['config']['volume']}: backed up successfully",
                    padded=True,
                )
            except Exception as ex:
                has_errors = True
                self.app.notify_manager.send_error(
                    f"{container['name']}: {self.app.get_exception_trace(ex)}",
                    padded=True,
                )
            finally:
                docker_container.start()

                self.app.notify_manager.send_info(
                    f"Started {container['name']} container",
                    padded=True,
                )

            return has_errors

        return self.backup_service(callback)
