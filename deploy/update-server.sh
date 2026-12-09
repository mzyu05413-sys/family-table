#!/usr/bin/env bash
set -Eeuo pipefail
archive=${1:-/home/ubuntu/family-table-web-v3.0.tar.gz}
app_dir=/home/ubuntu/family-table-web
stage_dir=$(mktemp -d /tmp/family-table-update.XXXXXX)
tar -xzf "$archive" -C "$stage_dir"
new_dir="$stage_dir/family-table-web"
test -f "$new_dir/backend/main.py"
test -f "$new_dir/dist/build/h5/index.html"
stamp=$(date +%Y%m%d-%H%M%S)
next_env="$app_dir/.venv-release-$stamp"
old_env="$app_dir/.venv-previous-$stamp"
python3 -m venv "$next_env"
"$next_env/bin/pip" install -r "$new_dir/deploy/requirements.txt"
backup="/home/ubuntu/family-table-backup-$(date +%Y%m%d-%H%M%S).tar.gz"
sudo systemctl stop family-table
if ! tar -czf "$backup" -C "$app_dir" backend dist deploy data; then
  sudo systemctl start family-table
  exit 1
fi
printf 'Backup saved: %s\n' "$backup"
swapped=0
rollback() {
  code=$?
  trap - ERR
  set +e
  sudo systemctl stop family-table
  if [ "$swapped" = 1 ]; then
    rm -f "$app_dir/.venv"
    mv "$old_env" "$app_dir/.venv"
  fi
  rm -rf "$app_dir/backend" "$app_dir/dist" "$app_dir/deploy" "$app_dir/data"
  tar -xzf "$backup" -C "$app_dir"
  sudo systemctl start family-table
  printf 'Update failed; rollback attempted. Check service logs. Backup: %s\n' "$backup" >&2
  exit "$code"
}
trap rollback ERR
mv "$app_dir/.venv" "$old_env"
swapped=1
ln -s "$next_env" "$app_dir/.venv"
rm -rf "$app_dir/backend" "$app_dir/dist" "$app_dir/deploy"
mkdir -p "$app_dir/backend" "$app_dir/dist" "$app_dir/deploy"
cp -R "$new_dir/backend/." "$app_dir/backend/"
cp -R "$new_dir/dist/." "$app_dir/dist/"
cp -R "$new_dir/deploy/." "$app_dir/deploy/"
sudo systemctl start family-table
sleep 2
sudo systemctl status family-table --no-pager
curl --fail --retry 5 --retry-connrefused --retry-delay 2 http://127.0.0.1:8080/api/health
printf '\nUpdate complete. Refresh the browser.\n'
trap - ERR
rm -rf "$stage_dir"
