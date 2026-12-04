from docker.models.containers import Container

from docker_backupper.backuppers.ContainerBackupper import ContainerBackupper
from docker_backupper.backuppers.Docker import docker
from docker_backupper.exceptions import (
    BackupFileError,
    BucketListError,
    ContainerCopyError,
    ContainerDumpError,
)
from docker_backupper.filesystem import create_tar_gz, remove_path
from docker_backupper.typehints import TypeConfigContainerMinio, TypeConfigContainerTypeName


class MinIO(ContainerBackupper[TypeConfigContainerMinio]):
    @property
    def _type(self) -> TypeConfigContainerTypeName:
        return "minio"

    @property
    def subject(self) -> str:
        return "MinIO buckets"

    def backup(self) -> bool:
        def callback(
            container: TypeConfigContainerMinio,
            docker_container: Container,
            backup_path: str,
        ) -> bool:
            has_errors = False

            buckets = self.__get_container_buckets(container, docker_container)
            buckets_count = len(buckets)

            if buckets_count == 0:
                self.app.notify_manager.send_warning(
                    f"No buckets found in {container['name']} container",
                    padded=True,
                )
                return False

            self.app.notify_manager.send_info(
                f"Found {buckets_count} buckets in {container['name']} container",
                padded=True,
            )

            for bucket in buckets:
                try:
                    self.__export_container_bucket(container, docker_container, bucket, backup_path)
                    self.app.notify_manager.send_success(
                        f"{bucket}: backed up successfully",
                        padded=True,
                    )
                except Exception as ex:
                    has_errors = True
                    self.app.notify_manager.send_error(
                        f"{bucket}: {self.app.get_exception_trace(ex)}",
                        padded=True,
                    )

            return has_errors

        return self.backup_service(callback)

    def __export_container_bucket(
        self,
        container: TypeConfigContainerMinio,
        docker_container: Container,
        bucket: str,
        path: str,
    ) -> None:
        backup_file = f"{self.app.backup_prefix}_{container['name']}_{bucket}.tar.gz"
        container_backup_file_path = f"/tmp/localminio_{bucket}"

        command = f"""
        bash -c '
            mc alias set localminio \
                "$MINIO_URL" \
                "$MINIO_ACCESS_KEY" \
                "$MINIO_SECRET_KEY" > /dev/null;
            mkdir -p {container_backup_file_path};
            mc mirror --quiet localminio/{bucket} {container_backup_file_path};
        '
        """

        exit_code, _ = docker.container_exec(
            docker_container,
            command,
            environment=self.__credentials(container),
        )
        if exit_code != 0:
            raise ContainerDumpError(container["name"], f"{bucket} bucket")

        try:
            docker.copy_from_container(docker_container, container_backup_file_path, path)
        except Exception as ex:
            raise ContainerCopyError(
                container["name"],
                f"{container_backup_file_path} bucket",
                path,
                str(ex),
            ) from ex

        exit_code, _ = docker.container_exec(docker_container, f'rm -rf "{container_backup_file_path}"')
        if exit_code != 0:
            self.app.log_manager.warning(
                f"Unable to remove {container_backup_file_path} file from {container['name']} container"
            )

        bucket_path = f"{path}/localminio_{bucket}"

        try:
            create_tar_gz(f"{path}/{backup_file}", bucket_path, ".")
        except OSError as ex:
            raise BackupFileError(path, backup_file) from ex

        try:
            remove_path(bucket_path)
        except OSError as ex:
            self.app.log_manager.warning(f"Unable to remove {bucket_path} folder: {ex!s}")

    def __get_container_buckets(self, container: TypeConfigContainerMinio, docker_container: Container) -> list[str]:
        command = """
        bash -c '
            mc alias set localminio \
                "$MINIO_URL" \
                "$MINIO_ACCESS_KEY" \
                "$MINIO_SECRET_KEY" > /dev/null;
            mc ls localminio | while read -r line; do \
                bucket="${line##* }"; \
                bucket="${bucket%/}"; \
                echo "$bucket"; \
            done
        '
        """

        exit_code, output = docker.container_exec(
            docker_container,
            command,
            environment=self.__credentials(container),
        )
        if exit_code != 0:
            raise BucketListError()

        buckets: list[str] = output.split("\n")

        return [b for b in (bucket.strip() for bucket in buckets) if b]

    @staticmethod
    def __credentials(container: TypeConfigContainerMinio) -> dict[str, str]:
        return {
            "MINIO_URL": container["config"]["url"],
            "MINIO_ACCESS_KEY": container["config"]["access_key"],
            "MINIO_SECRET_KEY": container["config"]["secret_key"],
        }
