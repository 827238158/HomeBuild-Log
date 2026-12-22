# QQ Bot 接入

每套 HomeBuild Log 可以接入一个 QQ 开放平台 Bot。登录后打开「维护 → QQ Bot」，保存 App ID 和密钥。选择群聊或私聊后开始绑定，按页面提示发送一次性绑定码，再回软件确认目标。

绑定通过软件主动连接 QQ 网关完成。Bot 需要有对应的群聊或私聊事件权限。如果收到沙箱提示，请先检查该 Bot 的发布范围和沙箱成员。群聊启用定时推送前，请由群主打开机器人的主动发言。可先手动发送一条测试消息，在 QQ 客户端确认实收，再开启周待办推送。

周待办每天在北京时间 09:30 和 19:30 发送。关闭后保留 Bot 配置；重新开启后从下一个计划时段发送。测试消息不含装修记录。

## 接续旧 Ubuntu 推送

本节适用于原先通过独立 Compose 服务运行周待办推送的实例。先用新镜像验证应用健康，并保证新设置页的周待办推送处于关闭状态。以下导入保留原 Bot、接收目标和已登记的时段。准备旧凭据文件绝对路径、旧容器 `/state` 对应的 Docker 卷名、旧服务读取凭据的附加组 GID、新应用镜像标签，以及新应用使用的 `.local-data` 绝对路径。可通过现有 Compose 配置和容器挂载信息核对路径与卷名。

在 Ubuntu 宿主机设置 `qq_credentials`、`qq_state_volume`、`qq_config_gid`、`homebuild_image` 和 `homebuild_data` 后执行：

```sh
import_qq_bot() {
  docker volume inspect "$qq_state_volume" >/dev/null || return
  docker run --rm --network none --read-only --cap-drop ALL \
    --user 10001:10001 --group-add "$qq_config_gid" \
    --mount "type=bind,source=$qq_credentials,target=/run/old-qq-credentials.json,readonly" \
    --mount "type=volume,source=$qq_state_volume,target=/run/old-qq-state,readonly" \
    --mount "type=bind,source=$homebuild_data,target=/app/.local-data" \
    --entrypoint python "$homebuild_image" -m app.qq_bot_migrate \
    --credentials /run/old-qq-credentials.json --state /run/old-qq-state/sends.sqlite3 "$@"
}

import_qq_bot --check
```

1. 预检通过后，在两个发送档次之间，从实际使用的旧 Compose 项目停止 `weekly-todo-push`，并核对旧容器已停止。
2. 执行 `import_qq_bot` 正式导入。确认页面显示原接收目标，再按需发送测试消息。测试消息实收后打开周待办推送，核对下一次推送时间。
3. 在下一计划档次确认 QQ 群内只收到一份清单。保留旧服务配置和卷，直到完成验收。

导入可以在新端推送关闭且配置一致时重试。如果导入或切换失败，先确保新端推送关闭，再恢复旧服务。若新调度已经登记过发送时段，请在档次之间恢复，并先核对旧服务接下来要发送的档次。
