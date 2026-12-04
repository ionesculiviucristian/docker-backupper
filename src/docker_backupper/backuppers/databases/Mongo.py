from docker.models.containers import Container

from docker_backupper.backuppers.databases.DatabaseBackupper import DatabaseBackupper
from docker_backupper.backuppers.Docker import docker
from docker_backupper.exceptions import (
    ContainerCopyError,
    ContainerDumpError,
    DatabaseListError,
)
from docker_backupper.typehints import TypeConfigContainerMongo, TypeConfigContainerTypeName


class Mongo(DatabaseBackupper[TypeConfigContainerMongo]):
    @property
    def _type(self) -> TypeConfigContainerTypeName:
        return "mongo"

    @property
    def subject(self) -> str:
        return "Mongo databases"

    def _dump_database(
        self,
        container: TypeConfigContainerMongo,
        docker_container: Container,
        database: str,
        path: str,
    ) -> None:
        backup_file = f"{self.app.backup_prefix}_{container['name']}_{database}.gz.bin"
        container_backup_file_path = f"/tmp/{backup_file}"

        command = f"""
        bash -c '
            rm -f "{container_backup_file_path}";
            mongodump \
                --username "$MONGO_USERNAME" \
                --password "$MONGO_PASSWORD" \
                --authenticationDatabase=admin \
                --quiet \
                --archive="{container_backup_file_path}" \
                --gzip \
                --db "{database}"
        '
        """

        exit_code, _ = docker.container_exec(
            docker_container,
            command,
            environment=self.__credentials(container),
        )
        if exit_code != 0:
            raise ContainerDumpError(container["name"], f"{database} database")

        try:
            docker.copy_from_container(docker_container, container_backup_file_path, path)
        except Exception as ex:
            raise ContainerCopyError(container["name"], f"{database} database", path, str(ex)) from ex

        exit_code, _ = docker.container_exec(docker_container, f'rm -f "{container_backup_file_path}"')
        if exit_code != 0:
            self.app.log_manager.warning(
                f"Unable to remove {container_backup_file_path} file from {container['name']} container"
            )

    def _list_databases(self, container: TypeConfigContainerMongo, docker_container: Container) -> list[str]:
        command = """
        bash -c '
            set -euo pipefail;
            if command -v mongosh >/dev/null 2>&1; then
                SHELL_CMD="mongosh";
            else
                SHELL_CMD="mongo";
            fi;
            $SHELL_CMD \
                --username "$MONGO_USERNAME" \
                --password "$MONGO_PASSWORD" \
                --authenticationDatabase=admin \
                --quiet \
                --eval "db.getMongo().getDBNames().join()"
        '
        """

        exit_code, output = docker.container_exec(
            docker_container,
            command,
            environment=self.__credentials(container),
        )
        if exit_code != 0:
            raise DatabaseListError()

        return [
            database.strip()
            for database in output.split(",")
            if database and database.strip() not in ("config", "local", "test")
        ]

    @staticmethod
    def __credentials(container: TypeConfigContainerMongo) -> dict[str, str]:
        return {
            "MONGO_USERNAME": container["config"]["username"],
            "MONGO_PASSWORD": container["config"]["password"],
        }
