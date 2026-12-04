from typing import ClassVar


class BackupError(Exception):
    pass


class MirrorError(Exception):
    pass


class ContainerDumpError(BackupError):
    action: ClassVar[str] = "dump"

    def __init__(self, container: str | None, subject: str, output: str = "") -> None:
        self.container = container
        self.subject = subject
        self.output = output

        super().__init__(container, subject, output)

    def __str__(self) -> str:
        message = f"Unable to {self.action} {self.subject} from {self.container} container"

        return f"{message}: {self.output}" if self.output else message


class ContainerSaveError(ContainerDumpError):
    action: ClassVar[str] = "save"


class ContainerCopyError(BackupError):
    def __init__(self, container: str | None, subject: str, target: str, output: str = "") -> None:
        self.container = container
        self.subject = subject
        self.target = target
        self.output = output

        super().__init__(container, subject, target, output)

    def __str__(self) -> str:
        message = f"Unable to copy {self.subject} from {self.container} container to {self.target}"

        return f"{message}: {self.output}" if self.output else message


class ContainerListError(BackupError):
    subject: ClassVar[str]

    def __str__(self) -> str:
        return f"Unable to list {self.subject}"


class DatabaseListError(ContainerListError):
    subject: ClassVar[str] = "databases"


class BucketListError(ContainerListError):
    subject: ClassVar[str] = "buckets"


class ServiceBackupError(BackupError):
    subject: ClassVar[str]

    def __init__(self, output: str = "") -> None:
        self.output = output

        super().__init__(output)

    def __str__(self) -> str:
        message = f"Unable to back up {self.subject}"

        return f"{message}: {self.output}" if self.output else message


class GitLabConfigBackupError(ServiceBackupError):
    subject: ClassVar[str] = "GitLab config"


class GitLabDataBackupError(ServiceBackupError):
    subject: ClassVar[str] = "GitLab data"


class BackupFileError(BackupError):
    def __init__(self, path: str, filename: str) -> None:
        self.path = path
        self.filename = filename

        super().__init__(path, filename)

    def __str__(self) -> str:
        return f"Unable to create {self.path}/{self.filename} file"


class MirrorConnectionError(MirrorError):
    mirror: ClassVar[str]

    def __init__(self, host: str) -> None:
        self.host = host

        super().__init__(host)

    def __str__(self) -> str:
        return f"Connection to {self.mirror} mirror at {self.host} failed"


class RSyncConnectionError(MirrorConnectionError):
    mirror: ClassVar[str] = "RSync"
