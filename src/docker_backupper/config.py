from collections.abc import Mapping
from typing import cast

from yaml import load

try:
    from yaml import CSafeLoader as Loader
except ImportError:
    from yaml import SafeLoader as Loader

from docker_backupper.paths import YAML_FILE_PATH
from docker_backupper.typehints import TypeConfig

REQUEST_TIMEOUT_SECONDS = 30


def merge_configs(default: Mapping[str, object], override: Mapping[str, object]) -> dict[str, object]:
    result = dict(default)

    for key, value in override.items():
        current = result.get(key)

        if isinstance(value, dict) and isinstance(current, dict):
            result[key] = merge_configs(current, value)
        elif value is not None:
            result[key] = value

    return result


default_config: TypeConfig = {
    "retention_days": 7,
    "container_types": {
        "gitlab": {"storage_path": ""},
        "minio": {"storage_path": ""},
        "mongo": {"storage_path": ""},
        "mysql": {"storage_path": ""},
        "postgres": {"storage_path": ""},
        "redis": {"storage_path": ""},
        "rabbitmq": {"storage_path": ""},
    },
    "containers": [],
    "logs": {"level": "DEBUG", "path": "/tmp"},
    "mirrors": {"ftp": [], "rsync": []},
    "mounts": {"binds": {"containers": []}, "storage_path": "", "volumes": []},
    "notifiers": {
        "email": {
            "active": False,
            "from_": "",
            "recipients": [],
            "smtp": {"host": "", "password": "", "port": 465, "username": ""},
        },
        "mattermost": {
            "active": False,
            "api_url": "",
            "channel": "",
            "retention_days": 3,
            "token": "",
        },
    },
}

if not YAML_FILE_PATH.exists():
    print(f"{YAML_FILE_PATH} not found, using default config!")
    config = default_config
else:
    with YAML_FILE_PATH.open() as stream:
        file_config: dict[str, object] = load(stream, Loader=Loader)
        config = cast(TypeConfig, merge_configs(default_config, file_config))
