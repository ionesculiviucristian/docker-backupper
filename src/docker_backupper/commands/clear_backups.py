from datetime import date
from pathlib import Path

import click
from tqdm import tqdm

from docker_backupper.App import app
from docker_backupper.backuppers import BACKUPPERS
from docker_backupper.cleaners import CleanerInstance
from docker_backupper.cleaners.FTPCleaner import FTPCleaner
from docker_backupper.cleaners.LocalCleaner import LocalCleaner
from docker_backupper.cleaners.RSyncCleaner import RSyncCleaner
from docker_backupper.datetimes import local_now
from docker_backupper.filesystem import directory_size

TODAY = "today"


def parse_backup_date(value: str) -> date:
    if value == TODAY:
        return local_now().date()

    try:
        return date.fromisoformat(value)
    except ValueError as ex:
        message = f"{value} is not a date in YYYY-MM-DD format or the `{TODAY}` keyword"
        raise click.BadParameter(message) from ex


def build_cleaners(*, ftp: bool, rsync: bool) -> list[tuple[str, CleanerInstance]]:
    backuppers = [backupper(app) for backupper in BACKUPPERS]
    local_paths = dict.fromkeys(backupper.config["local_storage_path"] for backupper in backuppers)
    mirror_paths = dict.fromkeys(backupper.config["mirror_storage_path"] for backupper in backuppers)

    cleaners: list[tuple[str, CleanerInstance]] = []

    local_cleaner = LocalCleaner(app, app.config)
    for path in local_paths:
        local_cleaner.add_path(str(Path(path).expanduser()))
    cleaners.append(("local", local_cleaner))

    if ftp:
        for ftp_mirror in app.config["mirrors"]["ftp"]:
            ftp_cleaner = FTPCleaner(app, ftp_mirror)
            for path in mirror_paths:
                ftp_cleaner.add_path(f"{ftp_mirror['storage_path']}/{path}")
            cleaners.append((f"{ftp_mirror['host']} FTP mirror", ftp_cleaner))

    if rsync:
        for rsync_mirror in app.config["mirrors"]["rsync"]:
            rsync_cleaner = RSyncCleaner(app, rsync_mirror)
            for path in mirror_paths:
                rsync_cleaner.add_path(f"{rsync_mirror['storage_path']}/{path}")
            cleaners.append((f"{rsync_mirror['host']} RSync mirror", rsync_cleaner))

    return cleaners


@click.command("clear-backups")
@click.option("--date", "backup_date", default=TODAY, help=f"Backup day to remove: YYYY-MM-DD or `{TODAY}`.")
@click.option("--ftp", is_flag=True, help="Also remove that day from the FTP mirrors.")
@click.option("--rsync", is_flag=True, help="Also remove that day from the RSync mirrors.")
@click.option("--yes", is_flag=True, help="Remove without asking for confirmation.")
def clear_backups(*, backup_date: str, ftp: bool, rsync: bool, yes: bool) -> None:
    folder_date = parse_backup_date(backup_date)

    try:
        found: list[tuple[CleanerInstance, list[str]]] = []

        for label, cleaner in build_cleaners(ftp=ftp, rsync=rsync):
            folders = cleaner.find_date_folders(folder_date)

            if len(folders) == 0:
                app.notify_manager.send_info(f"No {folder_date.isoformat()} backups found on {label}")
                continue

            app.notify_manager.send_info(f"Found {len(folders)} {folder_date.isoformat()} backups on {label}")

            for folder in folders:
                size = directory_size(folder) if isinstance(cleaner, LocalCleaner) else None
                suffix = f" ({tqdm.format_sizeof(size, 'B', 1024)})" if size is not None else ""
                app.notify_manager.send_info(f"{folder}{suffix}", padded=True)

            found.append((cleaner, folders))

        if len(found) == 0:
            return

        if not yes:
            total = sum(len(folders) for _, folders in found)
            click.confirm(f"Remove {total} backup folders of {folder_date.isoformat()}?", abort=True)

        app.notify_manager.send_action(f"Removing {folder_date.isoformat()} backups")

        for cleaner, folders in found:
            cleaner.remove_folders(folders)
    except click.Abort:
        app.notify_manager.send_warning("Nothing was removed")
        raise
    except Exception as ex:
        app.notify_manager.send_error(app.get_exception_trace(ex))
