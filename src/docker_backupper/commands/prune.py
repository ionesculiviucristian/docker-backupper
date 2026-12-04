from typing import cast

import click

from docker_backupper.App import app
from docker_backupper.backuppers.Docker import (
    TypeDockerBuildCachePruneResult,
    TypeDockerContainersPruneResult,
    TypeDockerImagesPruneResult,
    TypeDockerNetworksPruneResult,
    TypeDockerVolumesPruneResult,
    docker,
)


@click.command()
def prune() -> None:
    try:
        app.notify_manager.send_time(
            f"Started pruning docker at {app.get_current_datetime()} from {app.hostname} {app.external_ip}"
        )

        app.notify_manager.send_action("Pruning containers")
        result = cast(TypeDockerContainersPruneResult, docker.client.containers.prune())
        app.log_manager.debug(str(result))

        app.notify_manager.send_action("Pruning images")
        result = cast(
            TypeDockerImagesPruneResult,
            docker.client.images.prune(filters={"dangling": False}),
        )
        app.log_manager.debug(str(result))

        app.notify_manager.send_action("Pruning build cache")
        build_cache_result = cast(
            TypeDockerBuildCachePruneResult,
            docker.client.api.prune_builds(all=True),
        )
        app.log_manager.debug(str(build_cache_result))

        app.notify_manager.send_action("Pruning networks")
        result = cast(TypeDockerNetworksPruneResult, docker.client.networks.prune())
        app.log_manager.debug(str(result))

        app.notify_manager.send_action("Pruning volumes")
        result = cast(TypeDockerVolumesPruneResult, docker.client.volumes.prune())
        app.log_manager.debug(str(result))

        app.notify_manager.send_time(f"Finished pruning docker at {app.get_current_datetime()}")
    except Exception as ex:
        app.notify_manager.send_error(app.get_exception_trace(ex))
    finally:
        app.notify_manager.send_log_file()
