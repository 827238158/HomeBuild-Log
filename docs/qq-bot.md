# QQ Bot 使用与开发指南

每套 HomeBuild Log 可配置一个 QQ 机器人，绑定一个接收目标（一个 QQ 群或一个私聊）。软件自带周待办推送，其他通知功能可在后端复用同一个发送入口。

## 接入自己的 QQ 机器人

1. **启动并登录 HomeBuild Log。** 从项目的[快速开始](../README.md#快速开始)选择 Windows 或 Ubuntu。登录后打开「维护 → QQ Bot」。
2. **创建机器人。** 登录 [QQ 开放平台](https://q.qq.com/)，创建 QQ 机器人，取得 App ID 和 AppSecret。确认机器人可在目标群或私聊使用，并具备对应的消息事件权限。处于沙箱时，先按平台提示配置相应的测试范围。[QQ 官方接入文档](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/getting-started.html) · [事件订阅与权限](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/interface-framework/event-emit.html)
3. **保存凭据。** 在软件里填写「App ID」和「密钥」（AppSecret），点击「保存凭据」。密钥只填到软件设置页，避免贴到群里或写进代码。软件绑定时主动连接 QQ 网关，应用所在机器需要能访问 QQ 平台。
4. **选择群发或私发。** 在「接收目标」下选目标类型，点「开始绑定」，等页面显示一次性绑定码。

   | 想发到哪里 | 软件中选择 | 在 QQ 里怎么操作 |
   | --- | --- | --- |
   | 一个 QQ 群 | QQ群 | 先把机器人加入目标群，然后在群里 `@机器人`，消息正文只填绑定码。 |
   | 自己的私聊 | QQ 私聊 | 打开你与机器人的一对一会话，直接发送绑定码。 |

5. **确认并测试。** 回软件点「确认绑定」，再点「发送测试消息」。在刚绑定的 QQ 会话看到「HomeBuild Log · QQ Bot 测试消息」，就可以确认发送路径可用。测试消息不含装修记录。群聊请由群主开启机器人的主动发言，私聊请确认机器人资料卡允许主动发送。[QQ 主动消息规则](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/overview.html#主动消息与被动消息)
6. **启用周待办。** 测试实收后，打开「开启周待办推送」。应用运行时，每天北京时间 09:30 和 19:30 会推送未解决待办和本周已解决事项。关闭开关会保留凭据和接收目标。要从私聊切到群聊或换群，选择新类型并点「重新绑定」。确认更换目标时自动关闭周待办推送和指令，测试实收后再按需开启。设置页重新打开后显示最近一次定时发送结果；未确认或部分受理的档次不会自动重发，以免重复。

如果页面一直在等绑定消息，先检查群里是否 `@` 了正确的机器人、绑定码是否过期，以及 QQ 平台上的事件权限和沙箱范围。如果已经绑定但没有收到测试消息，再检查目标会话的主动发言权限。页面显示「QQ 已受理」时，仍需在 QQ 客户端确认实收。

## 在 QQ 查询待办

绑定后，在「维护 → QQ Bot → QQ 指令」打开开关。指令默认关闭，和周待办推送分别控制。开启后，后端运行期间会持续连接 QQ 网关，断线后自动重连。重新绑定期间会暂时中断监听。

- 私聊绑定时，在已绑定的私聊中发送 `/待办`。
- 群绑定时，在已绑定群中 @机器人 并发送 `/待办`。群内任何成员均可查询，回复在群内可见。

机器人会回复周待办里所有未完成事项，包括逾期、今天和未来的计划。清单过长时会提示到软件内查看全文。关闭指令后停止监听，周待办推送仍沿用自己的开关。

## 添加一条新指令

1. 打开 [qq_bot_commands.py](../backend/app/qq_bot_commands.py)，在 `COMMANDS` 上方定义处理函数。参数是业务数据库路径和北京时间，返回一个文本列表，每个元素是一条回复。例如：

   ```python
   def today(database: Path, now: dt.datetime) -> list[str]:
       return [f"今天是 {now:%Y-%m-%d}"]
   ```

2. 在现有 `COMMANDS` 字典内加一行 `"/日期": today,`，保留原有指令。监听器统一处理绑定目标校验、消息去重和回复。新指令共享 QQ 指令开关。
3. 重启更新后的后端，开启指令，在绑定会话发送 `/日期`（群内需 @机器人），核对日期。涉及业务数据时，按整个绑定群均可查看的范围选择回复内容。

## 添加一个内置通知功能

可以从「手动发送一条装修摘要」开始。现有的周待办推送给出了完整参考：`read_lists` 读业务数据，`render_pages` 生成文本，`BotService.send_weekly` 检查开关及发送时段，再通过 `BotService.send` 发到已绑定目标。[周待办内容实现](../backend/app/weekly_todo_push.py) · [Bot 服务实现](../backend/app/api/qq_bot.py)

1. **确定触发方式和内容。** 先写一个函数把业务数据整理成 `list[str]`，每个元素对应一条纯文本消息。用固定示例数据检查文案，再接到已登录的业务操作或定时任务上。
2. **复用现有的发送服务。** FastAPI 路由里从 `request.app.state.qq_bot` 取服务。发送前读取当前 Bot 配置，确认接收目标已绑定，再调用 `BotService.send(config, pages)`。群发和私发共用这个入口，凭据和目标由设置页提供。下面是可以放进一个已鉴权异步路由的示例；实际功能用上一步生成的正文替换示例文本。

   ```python
   import asyncio

   from fastapi import HTTPException, Request


   async def send_summary(request: Request):
       bot = request.app.state.qq_bot
       config = bot.store.read()
       if config is None or not config.recipient:
           raise HTTPException(409, "请先在维护页绑定 QQ 接收目标。")

       try:
           await asyncio.to_thread(bot.send, config, ["装修摘要示例"])
       except RuntimeError as exc:
           raise HTTPException(502, "QQ 发送失败，请检查机器人配置。") from exc
       return {"message": "QQ 已受理，请在目标会话确认实收。"}
   ```

3. **按需加入功能开关和调度。** 如果要让用户随时启停新功能，在 [Bot 配置存储](../backend/app/qq_bot_store.py)、[设置接口](../backend/app/api/qq_bot.py)和[设置页面](../frontend/src/QQBotSettings.tsx)增加独立的开关，发送前检查它。对于定时功能，参考现有 `run_schedule` 和 `claim_weekly`，为新功能使用自己的发送时段去重，再由[应用生命周期](../backend/app/main.py)负责启动和停止任务。
4. **先模拟，再用测试 Bot 确认实收。** 参考[已有测试](../backend/tests/test_qq_bot.py)里的 `test_bind_confirm_send_and_persist` 替换发送函数，验证正文、接收类型和目标，以及未绑定时的行为。加了开关或定时任务时，再验证关闭后不发、开启后同一时段只发一次。用项目的 Python 开发环境，在仓库根目录执行下面两行，然后用自己的测试群或私聊确认实收。

   ```powershell
   Set-Location backend
   python -m pytest tests/test_qq_bot.py tests/test_qq_command_gateway.py tests/test_weekly_todo_push.py
   ```

## 接续旧 Ubuntu 推送

本节适用于原先通过独立 Compose 服务运行周待办推送的实例。先用新镜像验证应用健康，并保证新设置页的周待办推送和指令均关闭。预检同时核对已有配置，若已配置其他 Bot 或目标，先核对配置，预检通过前保持旧服务运行。以下导入保留原 Bot、接收目标和已登记的时段。准备旧凭据文件绝对路径、旧容器 `/state` 对应的 Docker 卷名、旧服务读取凭据的附加组 GID、新应用镜像标签，以及新应用使用的 `.local-data` 绝对路径。可通过现有 Compose 配置和容器挂载信息核对路径与卷名。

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

导入可以在新端推送和指令均关闭且配置一致时重试。如果导入或切换失败，先确保新端推送关闭，再恢复旧服务。若新调度已经登记过发送时段，请在档次之间恢复，并先核对旧服务接下来要发送的档次。
