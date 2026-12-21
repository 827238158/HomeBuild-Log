#!/bin/sh
set -eu

cd "$(dirname "$0")"
deploy_dir=$(pwd -P)
project=${COMPOSE_PROJECT_NAME:-homebuild-log}
export COMPOSE_PROJECT_NAME="$project"

fail() {
    echo "$*" >&2
    exit 1
}

docker info >/dev/null || fail "无法连接 Docker，请确认 Docker Engine 已运行并使用 sudo 重试。"
docker compose version >/dev/null || fail "请先安装 Docker Compose v2。"
revision=$(git rev-parse --short=12 HEAD)
image="homebuild-log:$revision"
[ -z "$(git status --porcelain)" ] ||
    fail "源码有未提交的改动，无法按 Git 提交标记镜像。请从干净的克隆运行。"

# Compose 项目同名时，阻止其它克隆接管已经运行或停止的容器。
existing=$(docker ps --all --quiet --filter "label=com.docker.compose.project=$project" \
    --filter "label=com.docker.compose.service=app")
for container in $existing; do
    workdir=$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$container")
    [ "$workdir" = "$deploy_dir" ] || fail "同名 Compose 项目已在其他目录使用，请按现有部署的升级流程操作。"
done

unset HOMEBUILD_IMAGE HOMEBUILD_BIND_ADDRESS HOMEBUILD_PORT
if [ -e .env ]; then
    configured_image=$(sed -n 's/^HOMEBUILD_IMAGE=//p' .env)
    [ "$configured_image" = "$image" ] ||
        fail "当前目录已有不同版本的部署配置，请参考 memory/RUNBOOK.md 的源码更新流程。"
elif [ -e .local-data ]; then
    fail "检测到已有数据目录但缺少 .env，请先按部署手册核对配置。"
fi

if ! docker image inspect "$image" >/dev/null 2>&1; then
    mirror=${HOMEBUILD_BASE_IMAGE_PREFIX-docker.m.daocloud.io/library/}
    docker build \
        --build-arg "NODE_IMAGE=${mirror}node:24.17.0-alpine3.23" \
        --build-arg "PYTHON_IMAGE=${mirror}python:3.13.14-slim-bookworm" \
        --build-arg "NPM_REGISTRY=${HOMEBUILD_NPM_REGISTRY:-https://registry.npmmirror.com}" \
        --build-arg "PIP_INDEX_URL=${HOMEBUILD_PIP_INDEX_URL:-https://repo.huaweicloud.com/repository/pypi/simple/}" \
        --build-arg "APP_VERSION=$revision" --tag "$image" ..
fi

if [ ! -e .env ]; then
    (umask 077; set -C; sed "s/^HOMEBUILD_IMAGE=.*/HOMEBUILD_IMAGE=$image/" .env.example > .env)
fi
if [ ! -d .local-data ]; then
    install -d -m 0750 .local-data
    chown 10001:10001 .local-data
fi

docker compose --env-file .env up --detach --no-build --no-deps app
sh ./verify.sh
address=$(docker compose --env-file .env port app 8000)
echo "访问 http://$address"
echo "首次管理员密码：cd deploy && sudo docker compose --env-file .env logs app"
