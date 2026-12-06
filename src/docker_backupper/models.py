from typing import Annotated, Literal, Self, get_args

from pydantic import BaseModel, Field, model_validator


class ConfigModel(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _drop_none_values(cls, data: object) -> object:
        if isinstance(data, dict):
            return {key: value for key, value in data.items() if value is not None}

        return data


class RetentionConfig(ConfigModel):
    retention_days: int = 7


class LogsConfig(ConfigModel):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "DEBUG"
    path: str = "/tmp"


class SMTPConfig(ConfigModel):
    host: str = ""
    username: str = ""
    password: str = ""
    port: int = 465


class EmailConfig(ConfigModel):
    active: bool = False
    from_: str = ""
    recipients: list[str] = Field(default_factory=list)
    smtp: SMTPConfig = Field(default_factory=SMTPConfig)


class MattermostConfig(ConfigModel):
    active: bool = False
    api_url: str = ""
    channel: str = ""
    clear_channels: list[str] = Field(default_factory=list)
    container: str = ""
    retention_days: int = 3
    token: str = ""


class NotifiersConfig(ConfigModel):
    email: EmailConfig = Field(default_factory=EmailConfig)
    mattermost: MattermostConfig = Field(default_factory=MattermostConfig)


class BindPathConfig(ConfigModel):
    name: str
    path: str


class BindContainerConfig(ConfigModel):
    name: str
    paths: list[BindPathConfig] = Field(default_factory=list)


class BindsConfig(ConfigModel):
    containers: list[BindContainerConfig] = Field(default_factory=list)


class MountsConfig(ConfigModel):
    binds: BindsConfig = Field(default_factory=BindsConfig)
    storage_path: str = ""
    volumes: list[str] = Field(default_factory=list)


class MirrorConfig(RetentionConfig):
    host: str
    storage_path: str


class FTPCredentials(ConfigModel):
    username: str
    password: str
    port: int = 21


class FTPMirrorConfig(MirrorConfig):
    config: FTPCredentials


class RSyncCredentials(ConfigModel):
    username: str


class RSyncMirrorConfig(MirrorConfig):
    config: RSyncCredentials


class MirrorsConfig(ConfigModel):
    ftp: list[FTPMirrorConfig] = Field(default_factory=list)
    rsync: list[RSyncMirrorConfig] = Field(default_factory=list)


class GitLabSettings(ConfigModel):
    pass


class MinioSettings(ConfigModel):
    access_key: str
    secret_key: str
    url: str


class MongoSettings(ConfigModel):
    username: str
    password: str


class MysqlSettings(ConfigModel):
    username: str
    password: str


class PostgresSettings(ConfigModel):
    username: str
    password: str


class RabbitmqSettings(ConfigModel):
    volume: str


class RedisSettings(ConfigModel):
    password: str


class ContainerConfigBase(ConfigModel):
    name: str


class GitLabContainerConfig(ContainerConfigBase):
    type: Literal["gitlab"]
    config: GitLabSettings = Field(default_factory=GitLabSettings)


class MinioContainerConfig(ContainerConfigBase):
    type: Literal["minio"]
    config: MinioSettings


class MongoContainerConfig(ContainerConfigBase):
    type: Literal["mongo"]
    config: MongoSettings


class MysqlContainerConfig(ContainerConfigBase):
    type: Literal["mysql"]
    config: MysqlSettings


class PostgresContainerConfig(ContainerConfigBase):
    type: Literal["postgres"]
    config: PostgresSettings


class RabbitmqContainerConfig(ContainerConfigBase):
    type: Literal["rabbitmq"]
    config: RabbitmqSettings


class RedisContainerConfig(ContainerConfigBase):
    type: Literal["redis"]
    config: RedisSettings


type ContainerConfig = (
    GitLabContainerConfig
    | MinioContainerConfig
    | MongoContainerConfig
    | MysqlContainerConfig
    | PostgresContainerConfig
    | RabbitmqContainerConfig
    | RedisContainerConfig
)

type ContainerTypeName = Literal[
    "gitlab",
    "minio",
    "mongo",
    "mysql",
    "postgres",
    "rabbitmq",
    "redis",
]


class ContainerTypeConfig(ConfigModel):
    storage_path: str = ""


class Config(RetentionConfig):
    container_types: dict[ContainerTypeName, ContainerTypeConfig] = Field(default_factory=dict)
    containers: list[Annotated[ContainerConfig, Field(discriminator="type")]] = Field(default_factory=list)
    logs: LogsConfig = Field(default_factory=LogsConfig)
    mirrors: MirrorsConfig = Field(default_factory=MirrorsConfig)
    mounts: MountsConfig = Field(default_factory=MountsConfig)
    notifiers: NotifiersConfig = Field(default_factory=NotifiersConfig)

    @model_validator(mode="before")
    @classmethod
    def _drop_empty_containers(cls, data: object) -> object:
        if isinstance(data, dict) and isinstance(data.get("containers"), list):
            containers: list[object] = data["containers"]

            return {**data, "containers": [container for container in containers if container is not None]}

        return data

    @model_validator(mode="after")
    def _add_missing_container_types(self) -> Self:
        for name in get_args(ContainerTypeName.__value__):
            self.container_types.setdefault(name, ContainerTypeConfig())

        return self
