from docker_backupper.App import app
from docker_backupper.backuppers import BACKUPPERS
from docker_backupper.mirrors.RSync import RSync


def rsync_backup() -> list[str]:
    if not app.config["mirrors"]["rsync"]:
        app.notify_manager.send_warning("No RSync mirrors defined")
        return []

    cleanable_paths: set[str] = set()

    for rsync_mirror in app.config["mirrors"]["rsync"]:
        rsync_client = RSync(app, rsync_mirror)
        rsync_client.connect()

        app.notify_manager.send_connect(f"Connected to {rsync_mirror['host']}")

        for backupper in BACKUPPERS:
            backupper_instance = backupper(app)

            app.notify_manager.send_action(f"Transferring {backupper_instance.subject}")

            failed = False

            for source in app.get_backup_file_paths(backupper_instance.config["local_storage_path"]):
                if not rsync_client.transfer(source, backupper_instance.config["mirror_storage_path"]):
                    failed = True

            if not failed:
                cleanable_paths.add(backupper_instance.config["mirror_storage_path"])

    return list(cleanable_paths)
