#!/bin/bash
set -eu

exec uv run --project "$(dirname "$(readlink -f "$0")")" docker-backupper "$@"
