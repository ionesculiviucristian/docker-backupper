#!/bin/sh
set -eu

adduser -D -h "$SSH_HOME" "$SSH_USER"
echo "$SSH_USER:$SSH_PASSWORD" | chpasswd
mkdir -p "$SSH_HOME/.ssh"
echo "$SSH_PUBLIC_KEY" > "$SSH_HOME/.ssh/authorized_keys"
chmod 700 "$SSH_HOME/.ssh"
chmod 600 "$SSH_HOME/.ssh/authorized_keys"
chown -R "$SSH_USER:$SSH_USER" "$SSH_HOME"

ssh-keygen -A

exec /usr/sbin/sshd -D -e
