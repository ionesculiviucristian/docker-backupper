from collections.abc import Callable
from typing import Protocol

from docker_backupper.App import App
from docker_backupper.backuppers.Backupper import TypeBackupperConfigProperty
from docker_backupper.backuppers.databases.Mongo import Mongo
from docker_backupper.backuppers.databases.MySQL import MySQL
from docker_backupper.backuppers.databases.Postgres import Postgres
from docker_backupper.backuppers.databases.Redis import Redis
from docker_backupper.backuppers.mounts.Bind import Bind
from docker_backupper.backuppers.mounts.Volume import Volume
from docker_backupper.backuppers.services.GitLab import GitLab
from docker_backupper.backuppers.services.MinIO import MinIO
from docker_backupper.backuppers.services.RabbitMQ import RabbitMQ


class BackupperInstance(Protocol):
    @property
    def config(self) -> TypeBackupperConfigProperty: ...

    @property
    def subject(self) -> str: ...

    def is_backup_disabled(self) -> bool: ...

    def backup(self) -> bool: ...


BACKUPPERS: list[Callable[[App], BackupperInstance]] = [
    Bind,
    Volume,
    GitLab,
    MinIO,
    Mongo,
    MySQL,
    Postgres,
    RabbitMQ,
    Redis,
]
