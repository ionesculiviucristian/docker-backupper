#!/bin/bash
set -eu

cd "$(dirname "$(readlink -f "$0")")"

git pull --ff-only
uv sync --frozen
