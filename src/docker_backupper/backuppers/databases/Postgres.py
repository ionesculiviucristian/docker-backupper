from docker.models.containers import Container

from docker_backupper.backuppers.databases.DatabaseBackupper import DatabaseBackupper
from docker_backupper.backuppers.Docker import docker
from docker_backupper.exceptions import (
    ContainerCopyError,
    ContainerDumpError,
    DatabaseListError,
)
from docker_backupper.typehints import TypeConfigContainerPostgres, TypeConfigContainerTypeName


class Postgres(DatabaseBackupper[TypeConfigContainerPostgres]):
    @property
    def _type(self) -> TypeConfigContainerTypeName:
        return "postgres"

    @property
    def subject(self) -> str:
        return "Postgres databases"

    def _dump_database(
        self,
        container: TypeConfigContainerPostgres,
        docker_container: Container,
        database: str,
        path: str,
    ) -> None:
        backup_file = f"{self.app.backup_prefix}_{container['name']}_{database}.sql.gz"
        container_backup_file_path = f"/tmp/{backup_file}"

        command = f"""
        bash -c '
            set -euo pipefail;
            rm -f "{container_backup_file_path}";
            pg_dump \
                --no-owner \
                --no-privileges \
                --clean \
                --if-exists \
                --quote-all-identifiers \
                --dbname="{database}" \
            | gzip > "{container_backup_file_path}"
        '
        """

        exit_code, output = docker.container_exec(
            docker_container,
            command,
            environment=self.__credentials(container),
        )

        if exit_code != 0:
            raise ContainerDumpError(container["name"], f"{database} database", output)

        try:
            docker.copy_from_container(docker_container, container_backup_file_path, path)
        except Exception as ex:
            raise ContainerCopyError(container["name"], f"{database} database", path, str(ex)) from ex

        exit_code, output = docker.container_exec(docker_container, f'rm -f "{container_backup_file_path}"')
        if exit_code != 0:
            self.app.log_manager.warning(
                f"Unable to remove {container_backup_file_path} file from {container['name']} container"
            )

    def _list_databases(
        self,
        container: TypeConfigContainerPostgres,
        docker_container: Container,
    ) -> list[str]:
        command = """
        sh -c '
            set -eu;
            psql --dbname=postgres --tuples-only \
                --command="SELECT datname FROM pg_database WHERE datistemplate = false;"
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
            for database in output.splitlines()
            if database and database.strip() not in ("postgres", "test")
        ]

    @staticmethod
    def __credentials(container: TypeConfigContainerPostgres) -> dict[str, str]:
        return {
            "PGUSER": container["config"]["username"],
            "PGPASSWORD": container["config"]["password"],
        }
