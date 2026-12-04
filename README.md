# docker-backupper

Backs up data that lives in Docker containers, keeps a dated copy on the local disk, mirrors it to
remote FTP and rsync targets and removes copies older than the configured retention.

It talks to the Docker daemon through the Docker SDK, runs the dump command inside the container
itself and copies the result out, so nothing has to be installed next to the database.

## What it backs up

| Source   | How                                                                       |
| -------- | ------------------------------------------------------------------------- |
| MySQL    | `mysqldump` per database, gzipped                                         |
| Postgres | `pg_dump` per database, gzipped                                           |
| Mongo    | `mongodump --archive --gzip` per database                                 |
| Redis    | `redis-cli SAVE`, then the dump file as `tar.gz`                          |
| GitLab   | `gitlab-backup` plus `/etc/gitlab` configuration                          |
| MinIO    | `mc mirror` per bucket, then a `tar.gz` per bucket                        |
| RabbitMQ | the data volume, with the container stopped while it is copied             |
| Mounts   | bind mounts and named volumes, as `tar.gz`                                |

Notifications go to Mattermost and email, and every run writes a log file.

## Requirements

- Python 3.14 (see `.python-version`)
- [uv](https://docs.astral.sh/uv/)
- access to the Docker daemon (`docker ps` has to work for the user running the backup)
- `rsync` and `ssh` on the host, for the rsync mirror

## Setup

```bash
uv sync
npm install
cp config.example.yml config.yml
```

`npm install` wires the git hooks, one of which installs the locked dependencies after every pull.

Then edit `config.yml`: it is read from the current directory if present, otherwise from the project
root. `config.example.yml` documents every key by example - container names and credentials,
per-type local storage paths, FTP and rsync mirrors with their own retention, mounts and notifiers.
Anything left out falls back to a default.

## Usage

`run.sh` runs the CLI through uv and works from any directory:

```bash
./run.sh --help
./run.sh backup --ftp          # back up everything locally, then mirror to FTP
./run.sh postgres --rsync      # only Postgres, then mirror to rsync
./run.sh mount                 # only bind mounts and volumes
./run.sh prune                 # prune containers, images, build cache, networks, volumes
./run.sh clear-mattermost-messages
```

Commands: `backup`, `mysql`, `postgres`, `mongo`, `redis`, `gitlab`, `minio`, `rabbitmq`, `mount`,
`ftp-backup`, `rsync-backup`, `clear-backups`, `prune`, `clear-mattermost-messages`.

`clear-backups` removes one whole backup day, after listing what it found and asking for
confirmation:

```bash
./run.sh clear-backups --date today            # local storage
./run.sh clear-backups --date 2026-12-04       # a specific day
./run.sh clear-backups --date today --ftp --rsync
./run.sh clear-backups --date today --yes      # no prompt, for scripts
```

Every backup command takes the same flags:

| Flag                 | Effect                                                    |
| -------------------- | --------------------------------------------------------- |
| `--ftp` / `--rsync`  | back up locally, then mirror                              |
| `--ftp-only`         | mirror what is already on disk, without a new backup      |
| `--rsync-only`       | the same, for rsync                                       |
| `--clean-only`       | only apply retention to the local storage paths           |
| `--ftp-clean-only`   | only apply retention on the FTP mirror                    |
| `--rsync-clean-only` | only apply retention on the rsync mirror                  |

`ftp-backup` and `rsync-backup` mirror every backupper's local storage in one run.

## Scheduling

Copy `cron.sh.template`, point it at the checkout and call it from cron:

```cron
30 2 * * * /path/to/cron.sh >> /var/log/docker-backupper.log 2>&1
```

`run.sh` runs whatever is already installed and never reaches for the network, so a scheduled run
cannot fail on an unreachable index. Installing is the `post-merge` hook's job, which means a
checkout used for scheduled runs needs `npm install` too.

## Development

```bash
uv run ruff format .
uv run ruff check .
uv run ty check --error-on-warning src/
```

The husky `pre-commit` hook runs all three, `commitlint` checks the commit message against the
conventional-commits rules, and `post-merge` keeps the environment in step with `uv.lock`.
