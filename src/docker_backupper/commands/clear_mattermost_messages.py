from functools import partial

import click

from docker_backupper.App import app
from docker_backupper.backuppers.Docker import docker
from docker_backupper.notifiers.Mattermost import TypeContainerCommand


def find_container_command() -> TypeContainerCommand | None:
    container_name = app.config.notifiers.mattermost.container

    if not container_name:
        app.notify_manager.send_error("No Mattermost container configured, cannot delete posts permanently")
        return None

    container = docker.find_container(container_name)

    if container is None:
        app.notify_manager.send_error(f"Mattermost container {container_name} is not running")
        return None

    return partial(docker.container_exec, container)


@click.command()
def clear_mattermost_messages() -> None:
    try:
        app.notify_manager.send_time(
            f"Started clearing Mattermost messages at {app.get_current_datetime()} "
            f"from {app.hostname} {app.external_ip}"
        )

        run_in_container = find_container_command()

        if run_in_container is not None:
            result = app.notify_manager.mattermost.clear_messages(run_in_container)

            for channel in result["unreachable"]:
                app.notify_manager.send_error(f"Unable to read the posts of channel {channel}")

            app.notify_manager.send_info(f"Deleted {result['succeeded']} and failed {result['failed']}")

        app.notify_manager.send_time(f"Finished clearing at {app.get_current_datetime()}")
    except Exception as ex:
        app.notify_manager.send_error(app.get_exception_trace(ex))
    finally:
        app.notify_manager.send_report()
