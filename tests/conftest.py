import contextlib
import json
import os
import shutil
import socket
import subprocess
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from email import message_from_bytes, policy
from email.message import EmailMessage
from ftplib import FTP as FTPClient
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
import requests
from testcontainers.core.container import DockerContainer
from testcontainers.core.image import DockerImage
from testcontainers.core.wait_strategies import ExecWaitStrategy, HttpWaitStrategy, LogMessageWaitStrategy

from docker_backupper.App import App
from docker_backupper.App import app as global_app
from docker_backupper.models import Config

type AppFactory = Callable[[dict[str, Any]], App]

IMAGES_PATH = Path(__file__).parent / "images"
READY_TIMEOUT_SECONDS = 180.0
READY_INTERVAL_SECONDS = 0.5
FTP_LOG_FILE = "/var/log/vsftpd.log"
REQUEST_TIMEOUT_SECONDS = 30
HOST_INFO = ("backupper-test", "203.0.113.7")
MAIL_PATH = "/mail"


@pytest.fixture(scope="session", autouse=True)
def _global_app_logs(tmp_path_factory: pytest.TempPathFactory) -> None:
    logs = global_app.config.logs.model_copy(update={"path": str(tmp_path_factory.mktemp("logs"))})
    global_app.config = global_app.config.model_copy(update={"logs": logs})


@pytest.fixture
def storage_path(tmp_path: Path) -> str:
    path = tmp_path / "backups"
    path.mkdir()

    return str(path)


@pytest.fixture
def make_app(tmp_path: Path) -> AppFactory:
    def factory(config: dict[str, Any]) -> App:
        app = App()
        app.config = Config.model_validate({"logs": {"level": "DEBUG", "path": str(tmp_path)}, **config})

        return app

    return factory


def wait_until(probe: Callable[[], bool], subject: str) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS

    while time.monotonic() < deadline:
        with contextlib.suppress(Exception):
            if probe():
                return

        time.sleep(READY_INTERVAL_SECONDS)

    message = f"{subject} was not ready within {READY_TIMEOUT_SECONDS} seconds"
    raise RuntimeError(message)


def host_info() -> tuple[str, str]:
    return HOST_INFO


def use_global_config(monkeypatch: pytest.MonkeyPatch, config: Config) -> None:
    """Hand the global app a config, dropping the managers it cached from the one before."""
    for cached in ("log_manager", "notify_manager"):
        monkeypatch.delitem(global_app.__dict__, cached, raising=False)

    monkeypatch.setitem(global_app.__dict__, "hostname", HOST_INFO[0])
    monkeypatch.setitem(global_app.__dict__, "external_ip", HOST_INFO[1])
    monkeypatch.setattr(global_app, "config", config)


def container_name(service: str) -> str:
    return f"backupper-test-{service}-{uuid4().hex[:8]}"


def run_in_container(container: DockerContainer, command: str) -> str:
    result = container.exec(["sh", "-c", command])

    if result.exit_code != 0:
        message = f"`{command}` failed with {result.exit_code}: {result.output.decode(errors='ignore')}"
        raise RuntimeError(message)

    return result.output.decode(errors="ignore")


def is_port_free(port: int) -> bool:
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False

    return True


def find_free_port_block(size: int, start: int = 21100) -> range:
    for base in range(start, start + 2000, size):
        block = range(base, base + size)

        if all(is_port_free(port) for port in block):
            return block

    message = f"no block of {size} free ports found above {start}"
    raise RuntimeError(message)


def executable(name: str) -> str:
    path = shutil.which(name)

    if path is None:
        message = f"{name} is required to run these tests"
        raise RuntimeError(message)

    return path


@dataclass(frozen=True)
class ContainerServer:
    container: DockerContainer

    def read(self, path: str) -> str:
        return run_in_container(self.container, f'cat "{path}"')

    def exists(self, path: str) -> bool:
        return self.container.exec(["test", "-e", path]).exit_code == 0


@dataclass(frozen=True)
class FTPServer(ContainerServer):
    host: str
    port: int
    username: str
    password: str
    home: str

    def mirror_config(self, retention_days: int = 7) -> dict[str, Any]:
        return {
            "host": self.host,
            "storage_path": self.home,
            "retention_days": retention_days,
            "config": {"username": self.username, "password": self.password, "port": self.port},
        }

    def client(self) -> FTPClient:
        client = FTPClient()
        client.connect(self.host, self.port, timeout=30)
        client.login(self.username, self.password)

        return client


@dataclass(frozen=True)
class VsftpdServer(FTPServer):
    def log(self) -> str:
        return run_in_container(self.container, f'cat "{FTP_LOG_FILE}"')


@pytest.fixture(scope="session")
def ftp_image() -> Iterator[str]:
    with DockerImage(path=IMAGES_PATH / "ftp", tag="backupper-test-ftp:latest", clean_up=False) as image:
        yield str(image)


@pytest.fixture
def ftp_server(ftp_image: str) -> Iterator[VsftpdServer]:
    home = "/srv/mirror"
    passive_ports = find_free_port_block(5)

    container = (
        DockerContainer(ftp_image)
        .with_name(container_name("ftp"))
        .with_env("FTP_USER", "mirror")
        .with_env("FTP_PASSWORD", "secret")
        .with_env("FTP_HOME", home)
        .with_env("FTP_LOG_FILE", FTP_LOG_FILE)
        .with_env("FTP_PASV_MIN_PORT", str(passive_ports.start))
        .with_env("FTP_PASV_MAX_PORT", str(passive_ports[-1]))
        .with_exposed_ports(21)
    )

    for port in passive_ports:
        container.with_bind_ports(port, port)

    container.start()

    try:
        server = VsftpdServer(
            container=container,
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(21)),
            username="mirror",
            password="secret",
            home=home,
        )

        def logged_in() -> bool:
            server.client().quit()

            return True

        wait_until(logged_in, "FTP server")

        yield server
    finally:
        container.stop()


@dataclass(frozen=True)
class RSyncServer(ContainerServer):
    alias: str
    username: str
    home: str

    def mirror_config(self, retention_days: int = 7) -> dict[str, Any]:
        return {
            "host": self.alias,
            "storage_path": self.home,
            "retention_days": retention_days,
            "config": {"username": self.username},
        }


@pytest.fixture(scope="session")
def rsync_image() -> Iterator[str]:
    with DockerImage(path=IMAGES_PATH / "rsync", tag="backupper-test-rsync:latest", clean_up=False) as image:
        yield str(image)


@pytest.fixture
def rsync_server(
    rsync_image: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[RSyncServer]:
    home = "/srv/mirror"
    username = "mirror"
    alias = "backupper-test-rsync"
    key_path = tmp_path / "id_ed25519"

    subprocess.run(
        [executable("ssh-keygen"), "-q", "-t", "ed25519", "-N", "", "-C", alias, "-f", str(key_path)],
        check=True,
    )

    container = (
        DockerContainer(rsync_image)
        .with_name(container_name("rsync"))
        .with_env("SSH_USER", username)
        .with_env("SSH_PASSWORD", "secret")
        .with_env("SSH_HOME", home)
        .with_env("SSH_PUBLIC_KEY", key_path.with_suffix(".pub").read_text().strip())
        .with_exposed_ports(22)
    )
    container.start()

    try:
        config_path = tmp_path / "ssh_config"
        config_path.write_text(
            f"Host {alias}\n"
            f"    HostName {container.get_container_host_ip()}\n"
            f"    Port {container.get_exposed_port(22)}\n"
            f"    IdentityFile {key_path}\n"
            "    IdentitiesOnly yes\n"
            "    StrictHostKeyChecking no\n"
            "    UserKnownHostsFile /dev/null\n"
            "    LogLevel ERROR\n"
        )

        # ssh reads its user config from the passwd home, which no environment variable can move, so
        # the mirror reaches the container through a wrapper that points the real ssh at this config.
        wrapper_path = tmp_path / "bin"
        wrapper_path.mkdir()
        wrapper = wrapper_path / "ssh"
        wrapper.write_text(f'#!/bin/sh\nexec {executable("ssh")} -F "{config_path}" "$@"\n')
        wrapper.chmod(0o755)

        monkeypatch.setenv("PATH", f"{wrapper_path}{os.pathsep}{os.environ['PATH']}")

        def reachable() -> bool:
            login = subprocess.run(
                [str(wrapper), f"{username}@{alias}", "true"],
                check=False,
                capture_output=True,
            )

            return login.returncode == 0

        wait_until(reachable, "RSync server")

        yield RSyncServer(container=container, alias=alias, username=username, home=home)
    finally:
        container.stop()


@dataclass(frozen=True)
class MattermostServer(ContainerServer):
    name: str
    api_url: str
    channel: str
    token: str

    def notifier_config(
        self,
        retention_days: int = 3,
        *,
        clear_channels: list[str] | None = None,
        container: str = "",
    ) -> dict[str, Any]:
        return {
            "active": True,
            "api_url": self.api_url,
            "channel": self.channel,
            "clear_channels": clear_channels or [],
            "container": container,
            "retention_days": retention_days,
            "token": self.token,
        }

    def posted_messages(self) -> list[str]:
        return [
            json.loads(entry["body"])["message"]
            for entry in self.recorded()
            if entry["path"] == "/api/v4/posts" and "message" in entry["body"]
        ]

    def purge_calls(self) -> list[str]:
        if not self.exists("/mmctl-calls"):
            return []

        return self.read("/mmctl-calls").strip().splitlines()

    def refuse_purges(self) -> None:
        run_in_container(self.container, "touch /fail-mmctl")

    def seed(
        self,
        pages: list[dict[str, Any]] | Mapping[str, list[dict[str, Any]]] | None = None,
        *,
        fail: bool = False,
    ) -> None:
        by_channel = pages if isinstance(pages, Mapping) else {self.channel: pages or []}

        response = requests.post(
            f"{self.api_url.removesuffix('/api/v4')}/seed",
            json={"pages": by_channel, "fail": fail},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()

    def recorded(self) -> list[dict[str, str]]:
        response = requests.get(
            f"{self.api_url.removesuffix('/api/v4')}/recorded",
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()

        return response.json()


@pytest.fixture(scope="session")
def mattermost_image() -> Iterator[str]:
    with DockerImage(
        path=IMAGES_PATH / "mattermost",
        tag="backupper-test-mattermost:latest",
        clean_up=False,
    ) as image:
        yield str(image)


@pytest.fixture
def mattermost_server(mattermost_image: str) -> Iterator[MattermostServer]:
    name = container_name("mattermost")
    container = (
        DockerContainer(mattermost_image)
        .with_name(name)
        .with_exposed_ports(8080)
        .waiting_for(HttpWaitStrategy(8080, "/recorded"))
    )
    container.start()

    try:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(8080)

        yield MattermostServer(
            container=container,
            name=name,
            api_url=f"http://{host}:{port}/api/v4",
            channel="backups",
            token="mattermost-token",
        )
    finally:
        container.stop()


@dataclass(frozen=True)
class SMTPServer(ContainerServer):
    host: str
    port: int
    username: str
    password: str

    def notifier_config(self, *, password: str | None = None) -> dict[str, Any]:
        return {
            "active": True,
            "from_": "backups@example.com",
            "recipients": ["ops@example.com", "admin@example.com"],
            "smtp": {
                "host": self.host,
                "port": self.port,
                "username": self.username,
                "password": self.password if password is None else password,
            },
        }

    def messages(self) -> list[EmailMessage]:
        names = run_in_container(self.container, f'ls -1 "{MAIL_PATH}"').split()

        return [
            message_from_bytes(
                self.container.exec(["cat", f"{MAIL_PATH}/{name}"]).output,
                EmailMessage,
                policy=policy.default,
            )
            for name in names
        ]


@pytest.fixture(scope="session")
def smtp_image() -> Iterator[str]:
    with DockerImage(path=IMAGES_PATH / "smtp", tag="backupper-test-smtp:latest", clean_up=False) as image:
        yield str(image)


@pytest.fixture
def smtp_server(smtp_image: str) -> Iterator[SMTPServer]:
    container = (
        DockerContainer(smtp_image)
        .with_name(container_name("smtp"))
        .with_exposed_ports(465)
        .waiting_for(LogMessageWaitStrategy("listening on 465"))
    )
    container.start()

    try:
        yield SMTPServer(
            container=container,
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(465)),
            username="backupper",
            password="secret",
        )
    finally:
        container.stop()


POSTGRES_IMAGE = "postgres:18-alpine"
POSTGRES_CREATE_DATABASE = "CREATE DATABASE shop"
POSTGRES_SEED_DATABASE = "CREATE TABLE orders (id int, note text); INSERT INTO orders VALUES (1, 'first order')"


@dataclass(frozen=True)
class PostgresServer(ContainerServer):
    name: str
    username: str
    password: str

    def container_config(self, *, username: str | None = None, password: str | None = None) -> dict[str, Any]:
        return {
            "name": self.name,
            "type": "postgres",
            "config": {
                "username": self.username if username is None else username,
                "password": self.password if password is None else password,
            },
        }


@pytest.fixture(scope="session")
def postgres_server() -> Iterator[PostgresServer]:
    username = "postgres"
    password = "secret"
    container = (
        DockerContainer(POSTGRES_IMAGE)
        .with_name(container_name("postgres"))
        .with_env("POSTGRES_PASSWORD", password)
        # during its first start postgres listens on the socket only, so TCP tells the two servers apart
        .waiting_for(ExecWaitStrategy(["pg_isready", "--host", "127.0.0.1", "--username", username]))
    )
    container.start()

    try:
        run_in_container(container, f'psql --username {username} --command "{POSTGRES_CREATE_DATABASE}"')
        run_in_container(container, f'psql --username {username} --dbname shop --command "{POSTGRES_SEED_DATABASE}"')

        yield PostgresServer(
            container=container,
            name=str(container.get_wrapped_container().name),
            username=username,
            password=password,
        )
    finally:
        container.stop()


@pytest.fixture(scope="session")
def plain_ftp_image() -> Iterator[str]:
    with DockerImage(
        path=IMAGES_PATH / "ftp-plain",
        tag="backupper-test-ftp-plain:latest",
        clean_up=False,
    ) as image:
        yield str(image)


@pytest.fixture
def plain_ftp_server(plain_ftp_image: str) -> Iterator[FTPServer]:
    home = "/srv/mirror"
    passive_ports = find_free_port_block(5)

    container = (
        DockerContainer(plain_ftp_image)
        .with_name(container_name("ftp-plain"))
        .with_env("FTP_USER", "mirror")
        .with_env("FTP_PASSWORD", "secret")
        .with_env("FTP_HOME", home)
        .with_env("FTP_PASV_MIN_PORT", str(passive_ports.start))
        .with_env("FTP_PASV_MAX_PORT", str(passive_ports[-1]))
        .with_exposed_ports(21)
        .waiting_for(LogMessageWaitStrategy("listening on 21"))
    )

    for port in passive_ports:
        container.with_bind_ports(port, port)

    container.start()

    try:
        yield FTPServer(
            container=container,
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(21)),
            username="mirror",
            password="secret",
            home=home,
        )
    finally:
        container.stop()
