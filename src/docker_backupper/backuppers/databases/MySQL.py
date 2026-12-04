from docker.models.containers import Container

from docker_backupper.backuppers.databases.DatabaseBackupper import DatabaseBackupper
from docker_backupper.backuppers.Docker import docker
from docker_backupper.exceptions import (
    ContainerCopyError,
    ContainerDumpError,
    DatabaseListError,
)
from docker_backupper.typehints import TypeConfigContainerMysql, TypeConfigContainerTypeName


class MySQL(DatabaseBackupper[TypeConfigContainerMysql]):
    @property
    def _type(self) -> TypeConfigContainerTypeName:
        return "mysql"

    @property
    def subject(self) -> str:
        return "MySQL databases"

    def _dump_database(
        self,
        container: TypeConfigContainerMysql,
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
            echo -e "[mysqldump]\nuser=$MYSQL_USERNAME\npassword=$MYSQL_PASSWORD" \
            | mysqldump \
                --defaults-extra-file=/dev/stdin \
                --no-create-db \
                --skip-comments \
                --add-drop-table \
                --skip-add-locks \
                --routines \
                --triggers \
                --dump-date \
                --quote-names \
                "{database}" \
            | gzip > "{container_backup_file_path}"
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

    def _list_databases(self, container: TypeConfigContainerMysql, docker_container: Container) -> list[str]:
        command = """
        bash -c '
            set -euo pipefail;
            echo -e "[client]\nuser=$MYSQL_USERNAME\npassword=$MYSQL_PASSWORD" \
            | mysql \
                --defaults-extra-file=/dev/stdin \
                --execute="show databases" \
                --silent \
                --skip-column-names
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
            if database
            and database.strip()
            not in (
                "information_schema",
                "performance_schema",
                "mysql",
                "sys",
                "test",
            )
        ]

    @staticmethod
    def __credentials(container: TypeConfigContainerMysql) -> dict[str, str]:
        return {
            "MYSQL_USERNAME": container["config"]["username"],
            "MYSQL_PASSWORD": container["config"]["password"],
        }
