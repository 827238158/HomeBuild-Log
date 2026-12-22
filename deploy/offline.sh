# 共用离线部署步骤，由同目录脚本在切换到部署目录后载入。
unset HOMEBUILD_IMAGE
umask 077

fail() {
    echo "$*" >&2
    exit 1
}

lock_deployment() {
    exec 9>.upgrade.lock
    flock -n 9 || fail "已有部署任务占用目录，请稍后重试。"
}

compose() {
    docker compose --env-file .env "$@"
}

check_image() {
    [ "$(printf '%s' "$1" | wc -l)" -eq 0 ] || fail "镜像标签只能包含一行。"
    printf '%s\n' "$1" | grep -Eq '^[a-z0-9][a-z0-9._/-]*(:[0-9]+/[a-z0-9._/-]+)?:[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127}$' ||
        fail "需要带版本的镜像标签。"
}

configured_image() {
    [ "$(grep -c '^HOMEBUILD_IMAGE=' .env)" = 1 ] || fail ".env 应包含唯一 HOMEBUILD_IMAGE。"
    sed -n 's/^HOMEBUILD_IMAGE=//p' .env | tr -d '\r'
}

load_package() {
    check_image "$1"
    sha256sum --check SHA256SUMS
    archive=$(awk 'NR == 1 {sub(/^\*/, "", $2); print $2}' SHA256SUMS)
    # 校验包内标签，防止 docker load 重标记旧镜像。兼容旧脚本额外包装的一层 tar。
    kind=$(python3 - "$archive" "$1" <<'PY'
import json
import sys
import tarfile

path, expected = sys.argv[1:]
with tarfile.open(path) as outer:
    entries = outer.getmembers()
    wrapped = len(entries) == 1 and entries[0].name.endswith(".tar")
    if wrapped:
        archive = tarfile.open(fileobj=outer.extractfile(entries[0]))
    else:
        archive = outer
    manifest = json.load(archive.extractfile("manifest.json"))
    if len(manifest) != 1 or manifest[0].get("RepoTags") != [expected]:
        sys.exit("镜像归档与指定版本不一致，请核对离线包。")
    print("wrapped" if wrapped else "direct")
PY
    )
    if [ "$kind" = wrapped ]; then
        tar -xOzf "$archive" | docker load
    else
        docker load --input "$archive"
    fi
    docker image inspect "$1" >/dev/null
}

start_app() {
    compose up --detach --no-build --no-deps app && sh ./verify.sh
}
