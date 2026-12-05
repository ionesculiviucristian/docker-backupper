from pathlib import Path

import pytest
from pydantic import ValidationError

from docker_backupper import config as config_module
from docker_backupper.models import Config, PostgresContainerConfig

CONFIG_YAML = """
retention_days: 10
logs:
  level: INFO
  path: /srv/logs
containers:
  - name: shop-postgres
    type: postgres
    config:
      username: postgres
      password: secret
mirrors:
  ftp:
    - host: mirror.example.com
      storage_path: /home/backups
      retention_days: 30
      config:
        username: mirror
        password: secret
"""


def test_load_config_reads_the_yaml_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    yaml_path = tmp_path / "config.yml"
    yaml_path.write_text(CONFIG_YAML)
    monkeypatch.setattr(config_module, "YAML_FILE_PATH", yaml_path)

    config = config_module.load_config()

    assert config.retention_days == 10
    assert config.logs.level == "INFO"
    assert config.mirrors.ftp[0].config.port == 21
    assert config.mirrors.ftp[0].retention_days == 30


def test_load_config_falls_back_to_the_defaults_without_a_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_module, "YAML_FILE_PATH", tmp_path / "missing.yml")

    assert config_module.load_config() == Config()


def test_every_container_type_gets_a_storage_path() -> None:
    config = Config()

    assert sorted(config.container_types) == [
        "gitlab",
        "minio",
        "mongo",
        "mysql",
        "postgres",
        "rabbitmq",
        "redis",
    ]


def test_a_container_is_parsed_into_the_model_of_its_type() -> None:
    config = Config.model_validate(
        {
            "containers": [
                {
                    "name": "shop-postgres",
                    "type": "postgres",
                    "config": {"username": "postgres", "password": "secret"},
                }
            ]
        }
    )

    assert isinstance(config.containers[0], PostgresContainerConfig)


def test_an_unknown_container_type_is_rejected() -> None:
    with pytest.raises(ValidationError, match="union_tag_invalid"):
        Config.model_validate({"containers": [{"name": "shop", "type": "sqlite", "config": {}}]})


def test_a_container_without_its_settings_is_rejected() -> None:
    with pytest.raises(ValidationError, match="config"):
        Config.model_validate({"containers": [{"name": "shop-redis", "type": "redis"}]})


def test_empty_container_entries_are_dropped() -> None:
    config = Config.model_validate({"containers": [None]})

    assert config.containers == []


def test_keys_left_empty_in_the_yaml_file_keep_their_default() -> None:
    config = Config.model_validate({"retention_days": None, "logs": {"level": None, "path": "/srv/logs"}})

    assert config.retention_days == 7
    assert config.logs.level == "DEBUG"
    assert config.logs.path == "/srv/logs"
