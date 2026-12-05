#!/bin/sh
set -eu

mkdir -p /etc/gitlab/config_backup /var/opt/gitlab/backups
echo "gitlab_rails['backup_path'] = '/var/opt/gitlab/backups'" > /etc/gitlab/gitlab.rb

# the backups folder is the home of the gitlab-backup user, so it carries the shell dotfiles
for name in .bash_logout .bashrc .profile; do
    echo "$name of the gitlab-backup user" > "/var/opt/gitlab/backups/$name"
done

exec sleep infinity
