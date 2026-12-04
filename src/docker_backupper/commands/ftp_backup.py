from docker_backupper.App import app
from docker_backupper.backuppers import BACKUPPERS
from docker_backupper.mirrors.FTP import FTP


def ftp_backup() -> list[str]:
    if not app.config["mirrors"]["ftp"]:
        app.notify_manager.send_warning("No FTP mirrors defined")
        return []

    cleanable_paths: set[str] = set()

    for ftp_mirror in app.config["mirrors"]["ftp"]:
        ftp_client = FTP(app, ftp_mirror)
        ftp_client.connect()

        app.notify_manager.send_connect(f"Connected to {ftp_mirror['host']}")

        transferred_paths: set[str] = set()

        for backupper in BACKUPPERS:
            backupper_instance = backupper(app)

            if backupper_instance.config["local_storage_path"] in transferred_paths:
                continue

            transferred_paths.add(backupper_instance.config["local_storage_path"])

            app.notify_manager.send_action(f"Transferring {backupper_instance.subject}")

            failed = False

            for source in app.get_backup_file_paths(backupper_instance.config["local_storage_path"]):
                if not ftp_client.transfer(source, backupper_instance.config["mirror_storage_path"]):
                    failed = True

            if not failed:
                cleanable_paths.add(backupper_instance.config["mirror_storage_path"])

        ftp_client.quit()

    return list(cleanable_paths)
