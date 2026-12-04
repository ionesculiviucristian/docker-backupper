import shlex

from docker_backupper.App import App
from docker_backupper.exceptions import RSyncConnectionError
from docker_backupper.mirrors.Mirror import Mirror
from docker_backupper.typehints import TypeConfigMirrorRSync


class RSync(Mirror[TypeConfigMirrorRSync]):
    ssh_login: str

    def __init__(self, app: App, config: TypeConfigMirrorRSync) -> None:
        super().__init__(app, config)
        self.ssh_login = f"{self.config['config']['username']}@{self.config['host']}"

    @property
    def name(self) -> str:
        return "RSync"

    def connect(self) -> None:
        returncode, _, _ = self.app.run_command(["ssh", self.ssh_login, "true"])
        if returncode != 0:
            raise RSyncConnectionError(self.config["host"])

        self.app.log_manager.info(f"Established connection to RSync mirror at {self.config['host']}")

    def list_items(self, path: str) -> list[str]:
        returncode, stdout, _ = self.app.run_command(["ssh", self.ssh_login, f"ls -1 {shlex.quote(path)}"])
        if returncode != 0:
            self.app.notify_manager.send_error(f"Unable to list folders in {path} on {self.config['host']}")
            return []
        return stdout.splitlines()

    def remove_path_items(self, path: str) -> None:
        returncode, _, _ = self.app.run_command(["ssh", self.ssh_login, f"rm -rf {shlex.quote(path)}"])
        if returncode != 0:
            self.app.notify_manager.send_error(f"Unable to remove {path} on {self.config['host']}")

    def transfer(self, source: str, destination: str) -> bool:
        destination = self.app.generate_backup_path(f"{self.config['storage_path']}/{destination}")

        returncode, _, _ = self.app.run_command(["ssh", self.ssh_login, f"mkdir -p {shlex.quote(destination)}"])
        if returncode != 0:
            self.app.notify_manager.send_error(f"Unable to create {destination} on remote {self.config['host']}")
            return False

        returncode, _, _ = self.app.run_command(
            [
                "rsync",
                "--archive",
                "--verbose",
                "--secluded-args",
                "--info=progress2",
                "--rsh=ssh",
                source,
                f"{self.ssh_login}:{destination}",
            ]
        )
        if returncode == 0:
            self.app.notify_manager.send_success(f"Transferred {source} to {destination}")
            return True
        self.app.notify_manager.send_error(f"Unable to transfer {source} to {destination}")
        return False
