#!/bin/bash
set -eu

exec uv run --project "$(dirname "$(readlink -f "$0")")" --frozen --no-sync docker-backupper "$@"
