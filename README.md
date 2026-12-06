# docker-backupper

Backs up what lives inside your Docker containers: databases, buckets, queues, volumes and bind
mounts. It keeps a dated copy on the local disk, sends that copy to an FTP and an rsync target, and
deletes the copies older than you want to keep.

You do not have to install anything next to your databases. The dump runs inside the container that
already has the right tool, and only the finished file is copied out.

## What it backs up

| Source   | What you get                                                    |
| -------- | --------------------------------------------------------------- |
| MySQL    | one gzipped dump per database                                   |
| Postgres | one gzipped dump per database                                   |
| Mongo    | one gzipped archive per database                                |
| Redis    | a `tar.gz` of the saved dump file                               |
| GitLab   | the application backup plus the `/etc/gitlab` configuration     |
| MinIO    | one `tar.gz` per bucket                                         |
| RabbitMQ | a `tar.gz` of the data volume, with the container stopped       |
| Mounts   | a `tar.gz` per bind mount and per named volume                  |

Everything lands in a folder named after the day, under the storage path you chose for that kind of
container.

## What you need

- a machine with Docker, where `docker ps` works for the user that runs the backup
- Python 3.14 and [uv](https://docs.astral.sh/uv/)
- `rsync` and `ssh` on the host, if you use the rsync target

## Setting it up

```bash
uv sync
cp config.example.yml config.yml
```

Then open `config.yml` and fill it in. `config.example.yml` shows every setting with a value already
in place, so you can keep the lines you need and drop the rest: which containers to back up and with
which credentials, where the copies go, how many days to keep them, the FTP and rsync targets, and
where the notifications are sent. Anything you leave out falls back to a sensible default.

The file is read from the folder you run the command in, and from the project folder if it is not
there.

## Running it

`run.sh` works from any folder:

```bash
./run.sh backup --ftp          # back everything up, then send it to FTP
./run.sh postgres --rsync      # only Postgres, then send it to rsync
./run.sh mount                 # only bind mounts and volumes
./run.sh --help                # every command
```

There is one command per kind of container: `mysql`, `postgres`, `mongo`, `redis`, `gitlab`,
`minio`, `rabbitmq` and `mount`. `backup` runs all of them, one after the other.

Each of them takes the same flags:

| Flag                 | What it does                                         |
| -------------------- | ---------------------------------------------------- |
| `--ftp` / `--rsync`  | back up to the local disk, then send the copy on     |
| `--ftp-only`         | send what is already on the disk, without a new copy |
| `--rsync-only`       | the same, for rsync                                  |
| `--clean-only`       | only delete the local copies past their retention    |
| `--ftp-clean-only`   | only delete the old copies on the FTP target         |
| `--rsync-clean-only` | only delete the old copies on the rsync target       |

`ftp-backup` and `rsync-backup` send everything already on the disk in one go.

### Deleting a whole day

`clear-backups` removes one backup day from everywhere at once. It lists what it found and asks
before it deletes anything:

```bash
./run.sh clear-backups --date today
./run.sh clear-backups --date 2026-12-04
./run.sh clear-backups --date today --ftp --rsync
./run.sh clear-backups --date today --yes      # no question asked, for scripts
```

### Making room on the host

```bash
./run.sh prune
```

Removes stopped containers, unused images, the build cache, unused networks and unused volumes.

## What you see while it runs

Every run writes a log file with one line per file it touches, and sends messages to Mattermost and
email if you set those up.

In the channel you get the start and the end of the run, each step along the way, and every warning
and error the moment it happens. The lines for single files are not posted, because one night makes
thousands of them: they stay in the log file, which is uploaded to the channel at the end of the
run, under a one line summary of how much succeeded and how much failed. Email is quieter and only
arrives when something went wrong, with the log attached.

### Keeping the channel clean

```bash
./run.sh clear-mattermost-messages
```

Deletes the posts older than the number of days you set for Mattermost in `config.yml`, in every
channel you list under `clear_channels`; with no list, it cleans the channel it posts to. This one
also needs the name of your Mattermost container, and Mattermost started with local mode on
(`MM_SERVICESETTINGS_ENABLELOCALMODE=true`), because that is the only way it truly removes a post
instead of hiding it. The posts and their attachments leave the database for good and cannot be
brought back. Without that container running, the command deletes nothing and tells you so.

It only sees posts that are still there. A post someone else already deleted is kept by Mattermost
as a hidden row that this command cannot reach, so a channel cleaned by the app that writes to it
keeps growing in the database. Let this command do the deleting instead.

## Running it every night

Copy `cron.sh.template`, point it at this folder and call it from cron:

```cron
30 2 * * * /path/to/cron.sh >> /var/log/docker-backupper.log 2>&1
```

Watch the clock the server keeps: cron follows the machine's time zone, which is often UTC even when
you are not.

`run.sh` uses what is already installed and never goes out to the network, so a nightly run cannot
fail because a package index is down. To update, run `./deploy.sh`: it pulls the new version and
installs it.

## Working on it

```bash
uv run ruff format .
uv run ruff check .
uv run ty check --error-on-warning src/ tests/
uv run pytest
```

The `pre-commit` hook runs the first three and checks the commit message. The tests stay out of the
hook because they start real containers, which takes minutes.

The tests use no mocks: each one runs the real code against throwaway containers started with
[testcontainers](https://testcontainers.com/). They need a reachable Docker daemon, they pull a few
images the first time, and the FTP ones need a block of free ports on the host.
