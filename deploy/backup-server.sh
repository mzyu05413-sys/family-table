#!/usr/bin/env bash
set -Eeuo pipefail
app_dir=/home/ubuntu/family-table-web
backup_dir=/home/ubuntu/family-table-backups
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"
dest="$backup_dir/data-$(date +%Y%m%d-%H%M%S).tar.gz"
sudo systemctl stop family-table
trap 'sudo systemctl start family-table' EXIT
tar -czf "$dest" -C "$app_dir" data
tar -tzf "$dest" >/dev/null
printf 'Backup archive verified: %s\n' "$dest"
