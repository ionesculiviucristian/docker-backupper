#!/bin/sh
set -eu

adduser -D -h "$FTP_HOME" "$FTP_USER"
echo "$FTP_USER:$FTP_PASSWORD" | chpasswd
mkdir -p "$FTP_HOME" /var/run/vsftpd/empty
chown "$FTP_USER:$FTP_USER" "$FTP_HOME"

cat > /etc/vsftpd/vsftpd.conf <<CONF
background=NO
listen=YES
listen_ipv6=NO
anonymous_enable=NO
local_enable=YES
write_enable=YES
local_umask=022
dirlist_enable=YES
download_enable=YES
seccomp_sandbox=NO
chroot_local_user=NO
secure_chroot_dir=/var/run/vsftpd/empty
pam_service_name=vsftpd
pasv_enable=YES
pasv_address=127.0.0.1
pasv_min_port=$FTP_PASV_MIN_PORT
pasv_max_port=$FTP_PASV_MAX_PORT
xferlog_enable=YES
xferlog_std_format=NO
vsftpd_log_file=$FTP_LOG_FILE
log_ftp_protocol=YES
CONF

exec vsftpd /etc/vsftpd/vsftpd.conf
