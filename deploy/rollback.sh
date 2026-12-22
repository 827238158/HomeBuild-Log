#!/bin/sh
set -eu

if [ "$(id -u)" -ne 0 ]; then
    echo "请使用 sudo sh ./rollback.sh 运行。" >&2
    exit 1
fi

cd "$(dirname "$0")"
. ./offline.sh
lock_deployment
if [ ! -f .last-upgrade ]; then
    echo "缺少 .last-upgrade，无法确定旧镜像和备份。" >&2
    exit 1
fi

previous_image=$(sed -n 's/^previous_image=//p' .last-upgrade)
backup_path=$(sed -n 's/^backup_path=//p' .last-upgrade)
check_image "$previous_image"
current_image=$(configured_image)
new_image=$(sed -n 's/^new_image=//p' .last-upgrade)
previous_id=$(sed -n 's/^previous_id=//p' .last-upgrade)
[ -z "$new_image" ] || [ "$current_image" = "$new_image" ] || fail "恢复点与当前部署版本不匹配。"
[ -d .local-data ] && [ ! -L .local-data ] || fail "请核对当前数据目录。"
case "$backup_path" in
    "$PWD/.deployment-backups/"*) ;;
    *) echo "备份路径不在受控目录内，拒绝回退。" >&2; exit 1 ;;
esac
if [ ! -f "$backup_path" ] || [ "$(dirname "$(realpath "$backup_path")")" != "$PWD/.deployment-backups" ]; then
    echo "未找到迁移前备份：$backup_path" >&2
    exit 1
fi
if ! docker image inspect "$previous_image" >/dev/null 2>&1; then
    echo "旧镜像不存在：$previous_image" >&2
    exit 1
fi
if ! tar -tzf "$backup_path" >/dev/null 2>&1; then
    echo "备份归档损坏：$backup_path" >&2
    exit 1
fi
first_entry=$(tar -tzf "$backup_path" | sed -n '1p')
case "$first_entry" in
    .local-data/|./.local-data/) ;;
    *) echo "备份归档缺少 .local-data 顶层目录，拒绝回退。" >&2; exit 1 ;;
esac

[ -z "$previous_id" ] || [ "$(docker image inspect --format '{{.Id}}' "$previous_image")" = "$previous_id" ] ||
    fail "旧镜像标签已变更，无法安全回退。"

echo "风险：回退会停止服务，并用迁移前备份替换当前 .local-data。"
printf '请输入 RESTORE 确认：'
read -r confirmation
if [ "$confirmation" != "RESTORE" ]; then
    echo "已取消。"
    exit 1
fi

# 先在同一文件系统解包。停写后通过改名保留当前数据，解包失败时应用仍可用。
stage=$(mktemp -d "$PWD/.deployment-backups/restore-XXXXXX")
tar -xzf "$backup_path" -C "$stage"
[ -d "$stage/.local-data" ] && [ ! -L "$stage/.local-data" ] || fail "缺少可恢复的数据目录。"
chown -R 10001:10001 "$stage/.local-data"
chmod 0750 "$stage/.local-data"
failed_path="$stage/failed-data"
compose stop app
mv .local-data "$failed_path"
if ! mv "$stage/.local-data" .local-data; then
    mv "$failed_path" .local-data
    start_app
    fail "恢复目录切换失败，已还原原目录。"
fi
echo "回退前数据保存在 $failed_path"
sed -i "s|^HOMEBUILD_IMAGE=.*|HOMEBUILD_IMAGE=$previous_image|" .env
start_app
echo "已回退；失败版本数据另存为：$failed_path"
