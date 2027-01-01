# QQ Bot 使用与开发指南

Windows 和 Ubuntu Docker 版均已内置 QQ Bot，随主应用启动。每套 HomeBuild Log 可配置一个 QQ 机器人，绑定一个接收目标（一个 QQ 群或一个私聊）。软件自带周待办推送，其他通知功能可在后端复用同一个发送入口。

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
6. **按需启用周待办推送。** 应用运行时，每天北京时间 09:30 和 19:30 推送本周计划内的未办和当天已办。设置页显示最近一次发送结果，结果未确认或部分受理时不会自动重发。换群或私聊时使用「重新绑定」，确认后需重新开启推送和指令。

如果页面一直在等绑定消息，先检查群里是否 `@` 了正确的机器人、绑定码是否过期，以及 QQ 平台上的事件权限和沙箱范围。如果已经绑定但没有收到测试消息，再检查目标会话的主动发言权限。页面显示「QQ 已受理」时，仍需在 QQ 客户端确认实收。

## 在 QQ 查账和管理待办

在「维护 → QQ Bot → QQ 指令」开启功能。绑定私聊可直接发指令。绑定群需从成员列表选中机器人形成真实 @，群内成员均可查账、修改待办并看到回复。

同时打开「开启自然对话查询」后，绑定群里直接 `@机器人 明天有什么安排？` 或 `@机器人 瓷砖一共花了多少钱？` 即可查询，私聊可直接提问。MiMo 会按当前问题选择待办、账本或两者，也可以跨类别追问。用户描述与记录有出入时，机器人会指出实际记录。有多个候选时会请用户确认。自然对话中要求修改时，机器人会提示在哪个系统页面处理。已有待办写入仍可用 `/待办` 或 `/代办`。

- `/待办` 查询全部未办周待办，包含逾期和未来计划。`/代办` 是同一指令。带上问题就会按记录回答，例如 `/待办 明天有什么安排？`、`/待办 今天做完了什么？` 或 `/待办 冰箱验收做了吗？`。
- `/待办 明天新增量窗户` 新增一项。`/待办 今天完成了量窗户` 勾选完成。`/待办 把周五的选灯改到下周一` 改期。也可用完整名称改内容或取消勾选。
- `/待办 记一下，今天复尺和选灯都做完了，明天还要验收和订门` 一次记录多项。每条消息最多 10 项。完成或修改事项时，MiMo 会比对已有待办。昨天计划的事今天完成，原计划日期保留，实际完成日期单独记录。出现多个候选时，回复「次卧」或「第二条」即可继续。
- `/查账` 汇总全部账目。也可问 `/查账 瓷砖一共付了多少钱？`、`/查账 上个月付款最高的3笔是什么？` 或 `/查账 11月和12月各花了多少？`。可用商家、空间或装修阶段的简称。搜索覆盖账目标题、备注及相关名称。结果会显示实际查询范围、应用计算的金额和主要明细。

修改既有待办可以直接描述事项，原计划日有助于定位重名记录。新增如果漏写计划日，机器人会问安排在哪天，回复「明天」即可。日期按北京时间解释。批量操作会在候选确认后一起提交。

同一绑定会话共享最近 8 轮问答。群内可以真实 @ 机器人接着提问，或回复机器人刚提出的澄清。开始新的写入仍用 `/待办`。连续 15 分钟没有有效互动时，上下文和待确认操作一起清空，重启也会清空。查询和金额计算在本地完成，MiMo 会收到当前问题、短期问答和必要的候选及结果摘要。群里的回复对成员可见。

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
