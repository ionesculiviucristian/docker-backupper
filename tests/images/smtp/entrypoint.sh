#!/bin/sh
set -eu

openssl req -x509 -newkey rsa:2048 -nodes -days 1 \
    -subj "/CN=localhost" \
    -keyout /run/key.pem \
    -out /run/cert.pem

exec python -u /usr/local/bin/server.py
