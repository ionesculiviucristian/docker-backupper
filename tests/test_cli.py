import pytest
from click.testing import CliRunner

from docker_backupper.main import cli

COMMANDS = (
    "backup",
    "clear-backups",
    "clear-mattermost-messages",
    "ftp-backup",
    "gitlab",
    "minio",
    "mongo",
    "mount",
    "mysql",
    "postgres",
    "prune",
    "rabbitmq",
    "redis",
    "rsync-backup",
)


def test_every_command_is_registered() -> None:
    assert sorted(cli.commands) == sorted(COMMANDS)


@pytest.mark.parametrize("command", COMMANDS)
def test_a_command_describes_itself(command: str) -> None:
    result = CliRunner().invoke(cli, [command, "--help"])

    assert result.exit_code == 0
    assert f"Usage: cli {command}" in result.output
