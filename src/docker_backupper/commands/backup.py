import click

from docker_backupper.App import app
from docker_backupper.backuppers import BACKUPPERS
from docker_backupper.commands.ftp_backup import ftp_backup
from docker_backupper.commands.rsync_backup import rsync_backup
from docker_backupper.commands.run_ftp_cleaner import run_ftp_cleaner
from docker_backupper.commands.run_local_cleaner import run_local_cleaner
from docker_backupper.commands.run_rsync_cleaner import run_rsync_cleaner


@click.command()
@click.option("--clean-only", is_flag=True)
@click.option("--ftp-clean-only", is_flag=True)
@click.option("--ftp-only", is_flag=True)
@click.option("--ftp", is_flag=True)
@click.option("--rsync-clean-only", is_flag=True)
@click.option("--rsync-only", is_flag=True)
@click.option("--rsync", is_flag=True)
def backup(
    *,
    clean_only: bool,
    ftp_clean_only: bool,
    ftp_only: bool,
    ftp: bool,
    rsync_clean_only: bool,
    rsync_only: bool,
    rsync: bool,
) -> None:
    try:
        cleaner_paths: list[str] = []

        app.notify_manager.send_time(
            f"Started backup at {app.get_current_datetime()} on {app.hostname} {app.external_ip}"
        )

        backuppers = [backupper(app) for backupper in BACKUPPERS]

        if clean_only:
            return run_local_cleaner([backupper.config["local_storage_path"] for backupper in backuppers])

        if ftp_clean_only:
            return run_ftp_cleaner([backupper.config["mirror_storage_path"] for backupper in backuppers])

        if rsync_clean_only:
            return run_rsync_cleaner([backupper.config["mirror_storage_path"] for backupper in backuppers])

        if not ftp_only and not rsync_only:
            for backupper in backuppers:
                if backupper.is_backup_disabled():
                    app.notify_manager.send_warning(f"Backing up {backupper.subject} is disabled")
                    continue
                if backupper.backup():
                    cleaner_paths.append(backupper.config["local_storage_path"])

        if ftp or ftp_only:
            ftp_cleaner_paths = ftp_backup()
            run_ftp_cleaner(ftp_cleaner_paths)

        if rsync or rsync_only:
            rsync_cleaner_paths = rsync_backup()
            run_rsync_cleaner(rsync_cleaner_paths)

        if not ftp_only and not rsync_only:
            run_local_cleaner(cleaner_paths)

        app.notify_manager.send_time(f"Finished backup at {app.get_current_datetime()}")
    except Exception as ex:
        app.notify_manager.send_error(app.get_exception_trace(ex))
    finally:
        app.notify_manager.send_log_file()
