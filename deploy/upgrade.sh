#!/bin/sh
set -eu
cd "$(dirname "$0")"
. ./offline.sh

[ "$(id -u)" = 0 ] || fail "请使用 sudo sh ./upgrade.sh <新镜像标签> 运行。"
[ "$#" = 1 ] || fail "用法：sudo sh ./upgrade.sh homebuild-log:版本标签"
lock_deployment
new_image=$1
old_image=$(configured_image)
check_image "$old_image"
[ "$old_image" != "$new_image" ] || fail "升级版本与当前镜像标签相同，拒绝覆盖。"
[ -d .local-data ] && [ ! -L .local-data ] || fail "请核对现有 .local-data 目录。"
old_id=$(docker image inspect --format '{{.Id}}' "$old_image")
container=$(compose ps --quiet app)
[ -n "$container" ] || fail "请先确认当前应用正在运行。"
[ "$(docker inspect --format '{{.Image}}' "$container")" = "$old_id" ] ||
    fail "当前运行镜像与 .env 不一致，请先核对恢复版本。"

load_package "$new_image"
[ "$(docker image inspect --format '{{.Id}}' "$old_image")" = "$old_id" ] ||
    fail "旧镜像标签指向发生变化，请先核对版本。"
HOMEBUILD_IMAGE="$new_image" docker compose --env-file .env config --quiet
mkdir -p .deployment-backups
chmod 700 .deployment-backups
backup_path=$(mktemp "$PWD/.deployment-backups/local-data-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX.tar.gz")
marker=$(mktemp .deployment-backups/upgrade-XXXXXX)

# 配置切换前中断时，旧镜像仍可使用当前数据。新镜像启动后则必须走恢复流程。
recover() {
    status=$?
    trap - EXIT HUP INT TERM
    if [ "$(configured_image)" = "$old_image" ]; then
        echo "升级在切换前中断，正在恢复原应用。" >&2
        start_app || echo "请核对原版本的容器日志。" >&2
    else
        echo "升级未完成，请核对 .last-upgrade 并执行 sudo sh ./rollback.sh。" >&2
    fi
    exit "$status"
}
trap recover EXIT
trap 'exit 1' HUP INT TERM
compose stop app
tar -czf "$backup_path" .local-data
tar -tzf "$backup_path" >/dev/null
printf 'previous_image=%s\nbackup_path=%s\nnew_image=%s\nprevious_id=%s\n' \
    "$old_image" "$backup_path" "$new_image" "$old_id" > "$marker"
mv -f "$marker" .last-upgrade
sed -i "s|^HOMEBUILD_IMAGE=.*|HOMEBUILD_IMAGE=$new_image|" .env
start_app
trap - EXIT HUP INT TERM
echo "升级完成；迁移前备份：$backup_path"
