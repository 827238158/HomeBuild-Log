# 操作日志

只记录会影响未来判断的重要操作、迁移、部署、失败恢复和长期有效变更。不要写 Agent 身份、锁、阅读流水或普通进度。

| 日期 | 事项 | 摘要 |
| --- | --- | --- |
| 2027-01-01 | QQ 自然查询开关上线并为原群启用 | GitHub 应用提交 `919fdac54def` 已部署到 Ubuntu。同版 91 项后端回归、Ruff 和前端构建通过。真实 MiMo 以隔离数据纠正完成日期、接续查到空调款 ¥680.00，识别改账请求且隔离数据无写入。正式容器 HTTP、HTTPS、设置产物和 QQ 群网关通过，未发送实群测试消息。正式记录 190、账目 95、周待办 26、附件 0，SQLite revision 0025，完整性及外键正常。恢复点为 `deploy/.deployment-backups/local-data-pre-919fdac54def-20270101T054257Z.tar.gz`，已校验可读性及 SHA-256，配对旧镜像 `homebuild-log:46823a331d18`。 |
| 2027-01-01 | QQ 待办和查账接续对话上线 | 应用版本 `46823a331d18` 已推 GitHub 并部署 Ubuntu。90 项后端回归和 Ruff 通过，真实 MiMo 用虚构数据验证跨日更新原待办、回答候选澄清和账目简称及同义词检索。切换前后正式记录 190、账目 95、周待办 26、附件 0，SQLite revision 保持 0025，完整性和外键正常，HTTP、HTTPS 健康。恢复点为 `deploy/.deployment-backups/local-data-pre-46823a331d18-20270101T042129Z.tar.gz`，已校验 SHA-256，配对旧镜像 `homebuild-log:584a02fa3c80`。 |
| 2026-12-31 | 上线 QQ 自然问答与共享短期上下文 | GitHub `main` 发布应用提交 `584a02fa3c80`，Ubuntu 快进后构建并切换同标签镜像。旧镜像 `homebuild-log:233b78e3c5ea` 保留，`.last-upgrade` 配对 `deploy/.deployment-backups/local-data-pre-584a02fa3c80-20261231T103709Z.tar.gz`，已验证归档结构和 SHA-256。SQLite revision 保持 0025，完整性、外键、正式记录 184 条、账目 89 条、周待办 26 条、附件文件和条目均 0，切换前后一致。HTTP、HTTPS 和 QQ 网关通过，原群指令及推送已启用。线上 MiMo 以虚构数据通过元旦待办问答和跨月查账解析，未向群发送测试消息。 |
| 2026-12-22 | 本机旧恢复资料清理 | 按小主确认，核对当前数据与运行引用后，删除 8 月的本地导出包、旧数据库备份与基线、临时权限恢复资料、试用副本和验收产物。Windows 运行库保留，Ubuntu 端未执行清理。 |
| 2026-12-21 | QQ 群推送改为每天两次 | 取消北京时间 13:00，保留 09:30 和 19:30，推送镜像 `homebuild-log:qq-group-40f4e10efcdc`。线上配置核对及 5 项定向测试通过。 |
| 2026-12-21 | 调整 QQ 群推送时间 | 改为北京时间 09:30、13:00、19:30，推送镜像 `homebuild-log:qq-group-a9ba49afbb23`。上线后手动提交一条真实清单，QQ 已受理。 |
| 2026-12-21 | QQ 周待办切换为群发 | 群主启用主动发言后模拟清单实收。独立推送容器换为 `homebuild-log:qq-group-b09ce5896324`，只发已确认目标群，原四档时间保持。 |
| 2026-12-21 | 快速启动、QQ 推送与装修档案同版发布 | Windows、GitHub 与 Ubuntu 对齐 `6a8fa822b89a`。应用及推送共用源码镜像，沿用 HTTPS、只读挂载和推送状态卷。停写归档 `deploy/.deployment-backups/local-data-pre-source-20261221T134858Z.tar.gz` 通过 SHA-256 和归档比对，`.last-upgrade` 配对上一镜像 `homebuild-log:5de94884d1a4`。SQLite 保持 0025，完整性、外键、业务表计数及附件清单一致。 |
| 2026-12-21 | Ubuntu 启用 QQ 周待办推送 | 指定窗口为北京时间 09:30、12:50、17:00、21:00。基于线上 44435f90 镜像离线部署 `homebuild-log:44435f90-qq25-bd8e58a832e0`。迁移至 0025，业务表计数一致，HTTPS 健康，推送独立只读。恢复点为 `deploy/.deployment-backups/local-data-pre-qq25-20261221T111231Z.tar.gz`，已校验归档与 SHA-256。 |
| 2026-12-21 | 文本 AI 主备切换 | 本机与 Ubuntu 运行配置调整为 DeepSeek 主用、MiMo 备用，已复核顺序。语音仍用 MiMo。 |
| 2026-11-09 | Ubuntu 正式库批量建立主题 | 按正式记录超过 15 条建立 4 个进行中主题，增加 100 条正式记录关联和 3 条踩坑关联，覆盖 99 条正式记录与 3 条踩坑。复用服务端主题关联、版本和审计逻辑在单一事务提交，提交后详情及 SQLite 完整性校验通过。写入前在线备份位于应用容器持久化路径 `/app/.local-data/backups/pre-topic-batch-5p279ymw.sqlite3`，SHA-256 为 `1bbe6ba8ee4acb4cc9b3d0568d00257b3cca791dc489e62a9c251bd4fe6e5c63`。 |
| 2026-10-30 | 退款未知结果处理与UI交互修复 | 修复响应已保存但丢失后改备注可重复退款的链路：未确认前锁原UUID／内容，版本冲突仍重试同一笔；仅同请求的服务端明确回执解除未知状态。补一次导航确认、真实菜单优先Escape及全退焦点回退，无新迁移，未部署或修改真实账目；运行验证快照与实机边界见CURRENT。 |
| 2026-10-26 | 原付款登记退款的业务模型 | 按用户确认，采用保留原付款、自动关联普通退款流水的方案，支持部分／多次退款，专用外键与可编辑通用关系分离；净支出与实际日期口径保持。迁移0023接0022，历史关联留空；父版本CAS和请求幂等覆盖退款写入，通用编辑／删除／隐藏及来源删除均不可绕过。仅临时库验证，未升级真实库或部署，运行验证快照见CURRENT。 |
| 2026-10-04 | 调研笔记第一版与本地数据库升级 | 独立页面复用 research 正式记录，新增追加式调研过程和结论历史；通用 PATCH 同样保护历史并要求修正原因，旧结论注明原形成时间未知。原 issue 显示名称统一为“待办与问题”，不迁移类型枚举。升级前创建 SQLite 在线一致性备份 `.local-data/backups/pre-research-20261004-092558.sqlite3`（完整性 ok），本地从 0019 升至 `0020_add_research_history`；所有旧表逐行核对不变，包括 60 条正式记录、53 条来源、2 条调研、15 条问题、4 条关系、1 条踩坑和 2 条处理记录。新表均 0 行（现有调研的 conclusion 均为空），未修改真实业务内容。前端 145、后端 134 全量测试通过；迁移测试覆盖 0019 旧结论/空白结论、原字段保留、降级再升级。未部署 Ubuntu。 |
| 2026-07-20 | 文档系统替换为 AI 外部记忆层 | 旧项目管理式文档系统改为极简活文档；默认入口后续收敛为 `AGENTS.md`、`memory/MEMORY.md`、`memory/CURRENT.md`。 |
| 2026-07-21 | 记忆文件收纳到专门目录 | 将运行记忆文件移动到 `memory/`，根目录保留 `AGENTS.md`、`README.md`、`DESIGN.md`。 |
| 2026-08-03 | Ubuntu Docker 验证环境初始化 | `ubuntu26`（Ubuntu 26.04）已安装 Docker Engine 29.7.1、Buildx 0.36.0、Compose 5.3.1；Docker 服务开机自启，`hello-world` 容器验证通过。Docker Hub 拉取需临时启动 Mihomo，验证后代理已关闭；HomeBuild Log 项目镜像与持久化部署尚未验收。 |
| 2026-08-03 | HomeBuild Log 空数据容器实机验证 | 当前工作树已传至 `/home/pawel/workspace/HomeBuild-Log`，镜像 `homebuild-log:4a-20260715` 构建成功；前端首页、健康接口、SQLite/存储、只读根文件系统和容器重启持久化均通过。修复 Linux 运行锁缺少 PyJWT 与部署目录数值 UID/GID 赋权失败；真实数据、整机重启和局域网访问未验收。 |
| 2026-08-04 | 活文档与 Agent 记忆漂移检修 | 继续使用 `AGENTS.md` 与 `memory/` 轻量记忆层，未恢复旧 `docs/`、`tasks/`、`checklists/` 文档树；对齐 README 能力边界和 Ubuntu 状态，修正 Ubuntu 版本、迁移 current head、DESIGN 候选关联与 LOG 检索路由。 |
| 2026-08-04 | 项目记忆检索与归档提醒闭环 | 项目级 Hook 形成“定向检索—高信号失败摘要—结束归档提醒”链路：不自动写记忆、不保存完整命令或日志，普通成功和单次临时失败不升级；详细逻辑收纳在 `.codex/hooks/`，不重复写入 `AGENTS.md`。 |
| 2026-08-09 | README 改为用户手动维护 | `README.md` 不再随代码、部署或记忆变化由 Agent 自动更新；只有用户在当前任务中明确授权时才能修改，长期约束已写入 `AGENTS.md`。 |
| 2026-08-09 | Ubuntu 由 GitHub 源码更新容器 | `ubuntu26` 的 `/home/pawel/workspace/HomeBuild-Log` 已初始化为跟踪 `origin/main` 的 Git 仓库，并从提交 `425867a885ff` 构建镜像 `homebuild-log:425867a885ff`。Compose 容器启动后为 `healthy`，健康接口的应用、SQLite 与存储检查均为 `ok`，首页返回 HTTP 200；构建期间临时使用 Mihomo，结束后服务和 7890/9090 监听均已关闭。服务器当前仍为空数据验证环境，未做真实数据迁移验收。 |
| 2026-08-09 | Windows 真实数据迁移到 Ubuntu | Windows `.local-data` 经 SQLite 一致性快照和双层 SHA-256 校验后导入 `ubuntu26`，源数据和本地迁移包均保留。容器将数据库从 `0015_merge_procurement` 升级到 `0018_unify_relations`；迁移保护检查和计数核对确认 60 条记录、15 条问题、4 条关系、1 条旧待办备份无缺失。Compose 容器为 `healthy`，应用、SQLite 和存储检查均为 `ok`，Windows `127.0.0.1:8000` SSH 映射已恢复。 |
| 2026-08-18 | 独立踩坑记录功能落地 | 新增 `0019_add_pitfall_logs`，用独立踩坑与处理记录表保存轻量手工日志；处理状态由处理记录数量推导，AI 只在手动触发时汇总且不回写原始数据。 |
| 2026-08-20 | Windows 真实数据库升级到 0019 | 使用 SQLite 在线备份生成并校验唯一恢复点后，将真实数据库从 `0015_merge_procurement` 升级到 `0019_add_pitfall_logs`；完整性、外键和关键计数通过，健康接口 current/expected 一致。旧的 4 份 `0012–0015` 前备份已按授权删除。Windows 启动增加迁移门禁，健康接口增加 revision 检查，前端保留后端错误码。 |
| 2026-08-21 | 踩坑记录功能验收并同步远端 | 用户完成实机验收；功能代码、迁移、测试、启动保护和项目记忆以提交 `338866efaef9b526190ebdf3bdffb41673102e44` 推送到 `origin/main`。本地设计 Brief 已加入忽略规则，数据库、备份、密钥、依赖与构建产物未进入提交。 |
| 2026-08-21 | Ubuntu 真实数据容器升级到 0019 | `ubuntu26` 已快进到提交 `3cc054144ec1`，使用 Docker 国内镜像、npmmirror 和清华 PyPI 构建镜像 `homebuild-log:3cc054144ec1`。停止写入后完整备份 Ubuntu 唯一真实数据，SHA-256 校验通过；数据库从 `0018_unify_relations` 升级到 `0019_add_pitfall_logs`，64 条记录、57 条来源、16 条问题、5 条关系和 1 条旧待办备份均无缺失，新踩坑表初始为空。容器为 `healthy`，应用、revision、SQLite 和存储检查均为 `ok`，首页 HTTP 200；Mihomo 已关闭，7890/9090 未监听，旧镜像与迁移前备份保留。 |
| 2026-08-21 | Ubuntu Docker 开放家庭局域网访问 | `ubuntu26` 的 Compose 映射由 `127.0.0.1:8000` 改为仅绑定有线地址 `192.168.1.17:8000`，Windows 同网段直连首页和健康接口通过，容器保持 `healthy`、`restart: unless-stopped`，数据库 revision、SQLite 与存储均为 `ok`；UFW 当前不活动，已保存仅允许 `192.168.1.0/24` 访问该端口的规则但未贸然启用，Mihomo 7890/9090 保持关闭。手机实机登录和整机重启仍待验收。 |
| 2026-08-23 | Ubuntu 真实数据容器更新到移动端修复版 | `ubuntu26` 已快进到提交 `f255e5a89414`，用一次性临时 Dockerfile 通过 DaoCloud、npmmirror 和清华 PyPI 构建镜像 `homebuild-log:f255e5a89414`，全程未启用 Mihomo。停写后备份 `.local-data` 并通过 SHA-256 校验；新容器为 `healthy`，数据库仍为 `0019_add_pitfall_logs`，SQLite 完整性、存储和启动日志正常，65 条记录、59 条来源、16 条问题、7 条关系、1 条旧待办备份和 1 条踩坑均保留。服务继续只绑定 `192.168.1.17:8000`，Ubuntu 与同网段 Windows 首页、健康接口和登录接口可达；UFW 仍不活动，手机真实登录尚未验收。 |
| 2026-08-26 | 手机日期时间控件修复发布并部署 | 手机原生日期/时间控件收缩修复与前序部署记忆以提交 `1895a5f9c11b`（`修复手机界面BUG`）推送至 `origin/main`。`ubuntu26` 使用 DaoCloud、npmmirror 和清华 PyPI 构建并切换到同标签镜像，全程未启用 Mihomo；停写备份 SHA-256 通过。容器为 `healthy`，数据库仍为 `0019_add_pitfall_logs`，SQLite 完整性正常，65 条记录、59 条来源、16 条问题、7 条关系、1 条旧待办备份和 1 条踩坑均保留；服务继续绑定 `192.168.1.17:8000`，Ubuntu 与同网段 Windows 访问正常。 |
| 2026-09-08 | Ubuntu Docker 更新到手机和平板修复版 | `ubuntu26` 已快进到提交 `bc1115e92e8e`，使用一次性临时 Dockerfile 和 DaoCloud、npmmirror、清华 PyPI 构建并部署镜像 `homebuild-log:bc1115e92e8e`。因直连 GitHub 不可用，仅在拉取代码期间临时启用 Mihomo，构建和部署结束后服务及 7890/9090 监听均已关闭。停写备份 `.local-data` 的 SHA-256 校验通过；新容器为 `healthy`，数据库仍为 `0019_add_pitfall_logs`，SQLite 完整性正常，81 条记录、69 条来源、19 条问题、13 条关系、1 条旧待办备份、1 条踩坑和 0 条处理记录均保留。服务继续绑定 `192.168.1.17:8000`，Ubuntu 与同网段 Windows 首页和健康接口均验证通过。 |
| 2026-09-09 | 图表筛选交互口径明确 | 问题看板状态与严重程度采用交集筛选，两张图和明细统一使用服务端筛选结果；时间线趋势按月点击转换为整月日期范围。表单草稿与已应用条件分离，取消图表条件保留其他已应用条件。本地实现、回归和 GitHub 推送完成，Ubuntu 部署见下条。 |
| 2026-09-09 | 图表筛选版部署到 Ubuntu | Ubuntu 直连 GitHub 超时且临时代理发生 GnuTLS 握手中止；确认本地 `main` 与 GitHub `origin/main` 同为 `1d3d676584a6` 后，通过校验过的完整 Git bundle 将服务器仓库 fast-forward 到同一提交。使用 DaoCloud、npmmirror 和清华 PyPI 构建并部署 `homebuild-log:1d3d676584a6`，结束后 Mihomo 和代理端口均关闭。停写备份 SHA-256 通过；容器为 `healthy`，数据库保持 `0019_add_pitfall_logs`，SQLite 完整性正常，88 条记录、73 条来源、23 条问题、17 条关系、1 条旧待办备份、1 条踩坑和 0 条处理记录均保留；Ubuntu 与同网段 Windows 访问均通过。 |
| 2026-09-09 | 删除本次部署恢复点 | 用户确认无需保留后，已删除 `local-data-20260909T011504Z.tar.gz`、对应 SHA-256 文件和 `.last-upgrade`；此前中断步骤产生的重复备份也已删除。运行中的 `.local-data` 未改动，容器继续使用 `homebuild-log:1d3d676584a6` 且健康接口全部为 `ok`；本次部署不再具备一键数据回退条件。 |
| 2026-09-13 | 空间界面修复版部署到 Ubuntu | `ubuntu26` 通过 GitHub 直连 fast-forward 到提交 `e9bea3a8479a77ed035dc69c9115534fbff6d97a`，服务器工作树干净，使用 DaoCloud、npmmirror 和清华 PyPI 构建并部署镜像 `homebuild-log:e9bea3a8479a`，全程未启用 Mihomo。两个提交间没有数据库迁移文件变化，按用户此前决定未创建恢复点；容器为 `healthy`，数据库保持 `0019_add_pitfall_logs`，SQLite 完整性正常，89 条记录、73 条来源、23 条问题、19 条关系、1 条旧待办备份、2 条踩坑和 1 条处理记录均保留；Ubuntu 与同网段 Windows 访问均通过。一次性临时 Dockerfile 未改仓库构建文件，前端构建仅有既有 EChart 大分块提示；结束后 Mihomo 为 `inactive`，7890/9090 未监听。 |
| 2026-09-16 | 简化项目记忆职责与 Hook 审计 | MEMORY 只维护稳定事实和路由，CURRENT 只保留带日期的最近运行状态、待验收及待核实问题，完成事项归入 LOG；合并 PITFALLS 重复前端章节。Hook 采用非阻断审计提醒，不自动写记忆，不以文件是否更新作为完成标准；模拟信号和核实后的误报不为凑数归档。 |
| 2026-09-21 | 最新修复版部署到 Ubuntu | `ubuntu26` 通过 GitHub 直连 fast-forward 到提交 `cd76370c0f50`。清华 PyPI 未同步锁定的 `alembic==1.18.5`，核对国内镜像后改用阿里云 PyPI，与 DaoCloud、npmmirror 一起完成镜像构建；镜像 `homebuild-log:cd76370c0f50` 的 OCI 版本标签正确，全程未启用 Mihomo。两个提交间没有数据库迁移文件变化，本次未创建恢复点；容器为 `healthy`，数据库保持 `0019_add_pitfall_logs`，SQLite 完整性正常，95 条记录、79 条来源、23 条问题、21 条关系、1 条旧待办备份、2 条踩坑和 1 条处理记录均保留。Ubuntu 与同网段 Windows 访问通过，未认证未知 API 返回 401 且不是 HTML；合法 token 场景仍按 CURRENT 待核实项处理。 |
| 2026-09-24 | AI 模型配置更新 | 默认配置、本机私有配置和 `ubuntu26` 运行中容器的持久化配置均改为小米 `mimo-v2.6-pro` 优先、DeepSeek `deepseek-flash` 备用；密钥与其他配置未变。容器从有效配置读取到新模型且保持 `healthy`；未向模型服务发起真实请求，供应商接口兼容性待实际使用验证。 |
| 2026-09-24 | 恢复每轮记忆核对 | 项目规则要求结束前核对运行状态、当前未完成工作、长期决策、可复用陷阱和已验证命令；需要后续接手的本地工作写入 CURRENT。Stop Hook 每轮给非阻断提示，失败线索单独提示，不根据文件改动强制归档，也不自动写记忆。 |
| 2026-09-24 | 记忆核对改为 Stop Hook 一次性续行 | 仅在 AGENTS 写规则会受长上下文影响，非阻断 `systemMessage` 也不足以保证结束前核对。首次 Stop 以 `decision: block` 注入核对任务，续行后按 `stop_hook_active` 放行；是否写入仍按事实价值判断，不自动改文档。 |
| 2026-09-24 | 记录页 UI 调整部署到 Ubuntu | GitHub 直连超时、临时 Mihomo 代理又发生 GnuTLS 握手中止；确认本地 `main` 与 GitHub `origin/main` 一致后，经完整 Git bundle 校验并 fast-forward 到 `1a30fa93bf4c`。使用 DaoCloud、npmmirror 和阿里云 PyPI 构建并部署镜像 `homebuild-log:1a30fa93bf4c`，OCI 版本标签正确；两个提交间没有数据库迁移文件变化，按用户此前决定未创建恢复点。容器为 `healthy`，数据库保持 `0019_add_pitfall_logs`，SQLite 完整性正常，97 条记录、80 条来源、23 条问题、22 条关系、1 条旧待办备份、2 条踩坑和 2 条处理记录均保留；Ubuntu 与同网段 Windows 访问通过，结束后 Mihomo 和代理端口均关闭。 |
| 2026-09-25 | 录入页布局与模型选择部署到 Ubuntu | 前端改为宽屏快速记录、同行 44px 附件和保存按钮、四选项模型下拉和悬浮来源操作；提取接口支持 `mimo`、`deepseek`、`auto`、`local`，保留 `ai` 兼容。提交 `0d12038aab66` 经用户授权推送 GitHub `main`，Ubuntu 直连快进，使用 DaoCloud、npmmirror、阿里云 PyPI 构建并切换同标签镜像。无迁移变化；停写后备份 `.local-data` 并校验 SHA-256 与归档可读性，旧镜像及 `.last-upgrade` 保留。容器 `healthy`、revision `0019_add_pitfall_logs`、SQLite 完整性正常，97 条记录、80 条来源、23 条问题、22 条关系、1 条旧待办备份、2 条踩坑和 2 条处理记录均保留；Ubuntu 与同网段 Windows 首页 HTTP 200，服务仍仅绑定 `192.168.1.17:8000`，Mihomo 和代理端口关闭。自动化前端 125 项与相关后端 17 项通过，真实设备和真实模型请求尚未验收。 |
| 2026-09-25 | 语音录入与内网 HTTPS 方案落地到源码 | 录入页新增页面内录音并生成 WAV，停止后经鉴权接口调用现有 `mimo-v2.6-pro` 并把结果追加到草稿；HTTPS 采用可选 Caddy profile 与内网 CA，先并行 443，再在设备信任证书和验收后收回局域网 HTTP。真实小米接口对本机合成中文语音成功转写，未改数据库；Ubuntu 尚未部署，Caddy 镜像待用户按项目规则手动准备。 |
| 2026-09-25 | 语音录入与内网 HTTPS 并行部署 | 用户授权代为准备镜像并确认长期采用 Windows 修改、GitHub 同步、Ubuntu 拉取及重建容器。Ubuntu 直连快进到 `6e3b003`；Caddy 经 DaoCloud 官方镜像代理取得，摘要 `sha256:6aeddd44c3078b0f9a35206472a11420648a79c184603ef95957d0a20044cb2b`；应用用 DaoCloud、npmmirror、阿里云 PyPI 构建 `homebuild-log:825e98ee2a29`。停写后真实数据归档经 SHA-256 与可读性校验，CA 数据卷另存权限 600 的归档。新应用健康，Caddy 与应用均为 `unless-stopped`；HTTP 8000 和 HTTPS 443 并行，Ubuntu 与 Windows 通过 CA 验证 HTTPS 健康接口 200，未认证转写请求 401。正式容器鉴权转写接口对 4.5 秒合成中文 WAV 返回忠实转写，接口全程约 1.7 秒、模型处理约 1.6 秒。数据库 `0019_add_pitfall_logs`、完整性 `ok`，97 条记录、80 条来源、23 条问题、22 条关系、2 条踩坑和 2 条处理记录保留。Windows 当前用户已信任 CA；实际浏览器、手机和平板尚未验收，故未关闭局域网 HTTP。 |
| 2026-09-25 | 麦克风样式更新与旧备份清理 | 用户要求按钮无边框且图案与输入框右、下边缘等距，授权删除旧备份，并确认桌面 HTTPS 地址可用。前端将 44×44 透明点击区置于输入框内右下各 4px，按钮 SVG 居中；本地前端 129 项测试、lint、构建通过。提交 `b3fe9f5` 已推送 GitHub，Ubuntu 直连与临时代理失败后经校验过的增量 Git bundle 快进，用 DaoCloud、npmmirror、阿里云 PyPI 构建并切换镜像 `homebuild-log:b3fe9f56246e`。停写后备份、SHA-256 与归档结构校验通过；应用健康、HTTPS 200、数据库 revision 和 97 条记录等数量未变，Windows HTTPS 已取得含新样式的 CSS。`.last-upgrade` 已配对上一版 `825e98ee2a29` 与本次升级前备份；回退脚本增加 HTTPS profile 和预检，破坏性恢复未演练。用户授权下删除 18 个旧备份文件，保留最新数据备份、上一版镜像和权限 600 的 CA 卷备份。11 个更早的镜像标签未删，自动审批认为这超出了“旧备份”授权。 |
| 2026-09-28 | 工作区动效方向与反馈修正 | 用户允许主要工作区使用粒子、卡片 3D 倾斜和液态玻璃，随后明确取消鼠标跟随光斑；原生 React/CSS/Canvas 实现，不新增依赖。玻璃视觉不再拥有抽屉或控件的定位、滚动和子元素布局规则；具体规则见 DESIGN.md。 |
| 2026-09-28 | UI 修复版更新至 Ubuntu HTTPS 容器 | 服务器源码经完整 Git bundle 校验并 fast-forward 到 `a20cfdab4cde`（GitHub 直连超时、临时 Mihomo 又遇 GnuTLS 握手中止，结束后 Mihomo 已关闭）。使用一次性临时 Dockerfile、DaoCloud、npmmirror 和阿里云 PyPI 构建并切换 `homebuild-log:a20cfdab4cde`，无迁移变化。停写后归档 `.local-data`，SHA-256 `5c9041d5bcf0af90cdeb6b1fbab11794f853cdc966774d95d7be75e372260d6a` 与归档结构通过；应用健康，revision `0019_add_pitfall_logs`、SQLite 完整性及 98 条记录、81 条来源、23 条问题、23 条关系、1 条旧待办备份、2 条踩坑和 2 条处理记录在切换前后完全一致。仅替换 app，Caddy 容器及 CA 卷保留；Ubuntu HTTP/HTTPS 和 Windows 同网段 HTTP 健康接口通过。Windows curl 的 Schannel TLS 凭据错误未作为证书链验收，手机/平板与浏览器真实验收仍待完成。 |
| 2026-10-05 | 调研与全页面 UI 版更新至 Ubuntu HTTPS 容器 | Ubuntu 直连 GitHub fast-forward 到 `91e114ac01ae`，无需代理。一次性临时 Dockerfile 经 DaoCloud、npmmirror、阿里云 PyPI 构建 `homebuild-log:91e114ac01ae`。停写后数据归档 SHA-256 与结构通过，应用执行 `0020_add_research_history`；revision、SQLite 完整性和 102 条记录、86 条来源、23 条问题、27 条关系等既有数据保持，新增调研条目和结论历史表均为空。初次核对误把 revision 变化当作数据差异而保护性重启旧镜像，旧镜像无法识别已升级 revision；已立即切回新镜像并验证健康，未造成数据丢失。Caddy 容器及 CA 卷保留，Ubuntu HTTP/HTTPS 与 Windows 同网段 HTTP 健康接口通过，Mihomo 保持关闭。 |

- 2026-09-28：按用户确认重写 DESIGN.md，定位为可复用设计经验及体验底线；页面按实际任务选择组件，取消固定页面顺序与摘要卡必须三层的模板要求。同步完成本地界面精简，尚未部署。

- 2026-10-04：按用户要求项目级接入 Impeccable 4.5.0；保留官方技能与许可证，添加产品事实与项目约束，Windows 引擎 0.1.11 校验摘要并缓存于项目忽略目录。追加设计检测 Hook，保留现有三条记忆 Hook；不修改业务界面，不推送或部署。Hook 信任与真实自动触发待验收。

- 2026-10-06：按用户授权修正尺寸业务，以命名尺寸项替代固定宽高长，保留名称、顺序、重复测点和空方向；输入支持毫米/厘米/米，保存统一毫米，显示单位切换保持实际尺寸。近似与用途分开，错误数值/单位显式报错；本地提取与 AI 提示词保留不确定方向和用途。复测复用对象及关联信息，创建新记录并原子关联旧记录，旧数值和来源不复制为新事实，不自动替代旧记录。复用现有表及关系，无数据库迁移。前端 206 项全量与构建通过，后端 152 项全量通过，最终多段提取修正后 69 项相关回归及 Ruff 通过；真实 API 往返、投影与关联回滚通过，隔离桌面/窄屏表单检查通过。未部署；独立复核状态和当前采用模型未新增。

- 2026-10-07：按用户确认精简调研笔记，只保留主题与追加式调研过程。移除结论展示、编辑与历史入口，结论写入端点停用为 410，通用录入、修改和候选确认拒绝结论写入；兼容空旧字段且不清空已有内容。保留结论数据库字段和历史表，旧 concluded 仅在读取、筛选及统计中按 comparing 处理，不执行真实数据迁移。详情状态文字与下拉框同排同高 44px。未部署或推送。

- 2026-10-07：按用户实测反馈统一整改全页下拉，复用交互Hook、SVG箭头与Portal定位；限制隐藏原生代理尺寸和标签激活，主动聚焦禁止滚动，单选活动项只滚动菜单自身。调研两个状态入口接入公共组件，保留44px状态行和业务契约。前端212项全量与生产构建通过，多页面、边界、抽屉和多选来源菜单隔离浏览器检查通过；旧版隔离对照未复现用户现场位移，用户设备仍待复验。未部署、推送或操作真实数据库。

- 2026-10-10：Ubuntu 源码已同步的 `b9d8506` 通过此前完成的 DaoCloud、npmmirror、阿里云 PyPI 构建镜像 `homebuild-log:b9d850636254` 切换上线。本次无新迁移；SQLite 完整性、`0020_add_research_history` revision 与 10 类业务表计数在切换前后完全一致，应用健康，Ubuntu HTTP/HTTPS 健康接口通过，Mihomo 关闭。用户明确授权不创建本次新的数据恢复点；数据目录、Caddy 和 HTTPS 证书卷未删除。

- 2026-10-11：按用户实际使用习惯调整产品方向，四类业务页面承担日常新增与持续处理，统一录入降为辅助工具。完成首页/导航调整、账本和待办直接创建及原子来源保留；沿用调研、踩坑追加流程。前端220项全量与最终54项相关回归、构建通过；后端13项新增和47项相关回归、Ruff通过，隔离桌面/窄屏保存流程通过。尚未部署Ubuntu，真实数据未变。

- 2026-10-11：按用户确认实施主题与业务历史第一阶段。跨类型主题以关系聚合六类正式记录与独立踩坑，保留各自身份和追加机制；管理概览优先，手写现状配合服务端未完成待办、最近10条活动与30条分页时间线。支持多主题与人工选择，归档不联动子事项；调研界面改称调研事项。待办统一写入状态变化与独立进展，完成/重新打开保存结果和日期快照，升级前历史不回填。新增0021_add_topics_and_issue_activities，只创建四张表，临时升级/降级/再升级逐行验证旧表不变；真实库未升级。AI自动匹配留下一阶段。前端242项全量、类型检查与构建、后端最终全量178项（含主题12项）、app/tests与新迁移Ruff通过；隔离Edge1280/390验证模拟数据创建、关联解除、备注失败重试、详情修改刷新、主题预选记账及归档恢复，截图核对通过。保留既有未提交改动，未推送或部署，真实设备验收待完成。

- 2026-10-11：统一正式记录入口的常显主题与折叠补充信息/具体记录关联，主题聚合与直接记录关系保持独立；同主题候选优先，可搜索全项目，主题变化不清除关系。账本/待办、随手记与详情复用公共组件，待办处理人多选，调研专项创建/编辑扩展既有背景与关系字段并复用通用校验及事务审计，无新迁移。前端249项全量、后端179项全量、类型构建与改动检查通过；最终选项重试补充后48项目标回归和构建通过。隔离Edge1280/390模拟账本/待办/调研的创建编辑、关联搜索及失败保留草稿重试通过，真实数据未变、未推送部署。

- 2026-10-14：小主确认并实施管理可靠性与AI分阶段方向。待办使用独立可选截止日期，未来7天包含今天；正式记录采用必需读取版本和事务CAS，冲突保留草稿逐项对照。搜索纳入业务过程与主题／踩坑；AI首期只完善失败兜底、证据真实性和过期响应，后续上下文、引用、规模预算与追踪归AI_FOLLOWUP。语音按字段转文字铺开，转写失败报错，不增加备用供应商、不自动生成或保存业务字段。新增0022仅临时库验证，未迁移真实库、未推送部署。

- 2026-10-14：管理可靠性、AI首期与字段语音版部署至 Ubuntu。服务器 fast-forward 到 `3cb8894`，通过 DaoCloud、npmmirror、阿里云 PyPI 构建并切换 `homebuild-log:3cb8894c0795`。停写后创建并校验 `.local-data` 恢复点，连续执行0021/0022迁移；SQLite 完整性和既有10类业务表计数保持，新主题/待办历史表为空，旧记录版本初始化为1、旧截止日期为空。应用 healthy，HTTP/HTTPS 健康接口通过，Caddy与证书卷保留，Mihomo关闭。

- 2026-10-15：语音与UI修复版部署至 Ubuntu。服务器 fast-forward 到 `5a9641c`；DaoCloud Node 元数据请求临时502，改用服务器已缓存的同版本基础镜像，npm与PyPI继续使用国内源完成构建 `homebuild-log:5a9641c97cbf`，无需代理。本次无迁移，停写归档及SHA-256校验通过，切换前后12类业务表计数、SQLite完整性与0022 revision一致。应用 healthy，HTTP/HTTPS健康接口通过，Caddy和证书卷保留，Mihomo关闭。

- 2026-10-16：按小主确认实施调研阅读优先与全系统界面精简。调研详情以过程为主，追加按需展开，归档后先恢复再追加；主题／背景／关联收纳到折叠事项信息，保留版本、草稿与冲突保护。接口新增归档409拒写及追加读取版本CAS，不做数据库迁移。全系统移除冗余研发说明、取消文本域缩放手柄、对齐踩坑经过与主题；超长转写草稿随收起保留。前端283项全量、后端调研7项、相关Ruff、类型构建和五种宽度隔离Edge模拟验收通过。此版本后来已部署。

- 2026-10-17：Ubuntu 服务更新至 `6b9f6888a395`。服务器源码已与本地及 GitHub `main` 对齐；一次性临时 Dockerfile 通过 DaoCloud、npmmirror 和阿里云 PyPI 构建 `homebuild-log:6b9f6888a395`，清华 PyPI 缺少锁定的 `alembic==1.18.5` 后经国内镜像核对切换到阿里云源。按小主明确要求未创建本次恢复点；仅重建 app，Caddy 与 HTTPS 证书卷保留。新容器 healthy，SQLite 完整性 `ok`、revision `0022_add_due_date_and_record_version`、35 张业务表均验证通过，`192.168.1.17` 的 HTTP/HTTPS 健康接口返回 200；Mihomo 未启用且最终 inactive。

- 2026-10-17：小主确认全项目按钮统一采用参考图的轻拟态质感，同时保留主次、危险操作与不同控件用途。独立操作使用胶囊圆角、双阴影和按压内凹，主蓝／次浅灰／危险浅红；内容卡片、导航、选择器、菜单、文字展开和语音不直接套用。新增公共按钮材质入口并补充主次语义类，不改业务行为。最终前端283项全量、类型构建及四种宽度24组隔离Edge模拟检查通过，截图核对完成，未提交部署；真实设备仍待验收。

- 2026-10-17：按小主截图反馈移除空间卡片中的统计范围解释，公共图表“按分类操作”改为“选择分类”；补齐遗漏的图表分类和主题菜单重试按钮，将公共辅助按钮从浅灰调整为浅蓝、选中分类为蓝底白字。触屏导航补足44px，不改统计／筛选业务逻辑。前端283项全量、最终类型构建和六种宽度12组隔离Edge模拟验收通过，覆盖触摸／键盘筛选清除、空间切换、错误重试及平板旋转，未提交部署。

- 2026-10-17：图表筛选视觉经公开案例调研与小主确认后落地，最新要求为标题旁纯图标取消，不新增已选项／处理中等说明文字。移除常驻操作提示和分散取消按钮，分类收为标题栏图标菜单；筛选图表同项再点取消，单独清除不影响其他维度，空结果仍可清除，账本保持打开明细。选中反馈集中在图形，不加整卡蓝框。前端290项全量与最终构建通过，四种宽度8组隔离Edge模拟验收通过；未提交部署，真实设备待验收。

- 2026-10-18：Ubuntu Docker 服务更新至 `b71b8c766d9a`。服务器通过已验证的 Mihomo 代理完成 GitHub fast-forward，随后关闭代理；以 DaoCloud、npmmirror 和阿里云 PyPI 的一次性临时 Dockerfile 构建并切换 `homebuild-log:b71b8c766d9a`，无后端或数据库迁移。本次未创建数据恢复点，仅重建 app，Caddy 与 HTTPS 证书卷保留。新容器 healthy，SQLite 完整性 `ok`、revision `0022_add_due_date_and_record_version`、35 张业务表均通过，`192.168.1.17` 的 HTTP/HTTPS 健康接口返回 200，Mihomo 最终 inactive。

- 2026-10-20：Ubuntu Docker 服务更新至 `b4fdfb9beb8e`。Mihomo 到 GitHub 的 TLS 握手中止后未重复尝试，改由本地与服务器两端 `git bundle verify` 校验的完整 Git bundle 将源码 fast-forward；临时 bundle 与后台构建日志均在验收后清理。以 DaoCloud、npmmirror 和阿里云 PyPI 的一次性临时 Dockerfile 构建并切换 `homebuild-log:b4fdfb9beb8e`，无数据库迁移；仅重建 app，Caddy 与 HTTPS 证书卷保留，未创建数据恢复点。新容器 healthy，SQLite 完整性 `ok`、revision `0022_add_due_date_and_record_version`、35 张业务表和 `192.168.1.17` 的 HTTP/HTTPS 健康接口均通过，Mihomo 最终 inactive。

| 2026-10-20 | 新增正式记录归属必填 | 按用户要求，新建六类正式记录必须选择至少一个空间和一个装修阶段；原始来源允许先保存，历史编辑／追加和已确认候选重复确认保持兼容，不自动补归属。前端常显必填与草稿保护，服务端统一创建边界校验，失败原子回滚；无数据库迁移，尚未部署。 |

- 2026-10-20：Ubuntu Docker 服务更新至 `0717dba1dbdb`。完整 Git bundle 经本地与服务器验证后将源码 fast-forward；使用 DaoCloud、npmmirror 和阿里云 PyPI 的一次性临时 Dockerfile 构建并切换 `homebuild-log:0717dba1dbdb`，无数据库迁移，未创建数据恢复点。新容器 healthy，SQLite 完整性 `ok`、revision `0022_add_due_date_and_record_version`、35 张业务表以及 `192.168.1.17` 的 HTTP/HTTPS 健康接口均通过；Caddy 保留运行，Mihomo inactive，临时 bundle 和构建日志已清理。
| 2026-10-23 | AI重心转向近期回顾 | 小主明确取消候选原文摘录需求，现有整理降为辅助；新增手动只读近期回顾，以正式记录与追加历史回答进展、跟进、待确认，保留可点击引用；不自动创建或改写业务。无迁移、不清理旧数据、尚未部署。 |
- 2026-10-23 首版验证：前端400项、类型检查和构建通过；后端全量264项及最终回顾8项定向、Ruff通过。隔离Edge三宽度核对引用跳转及返回结果保留，真实模型质量与实机体验待验收；未部署。

- 2026-10-23：Ubuntu Docker 服务更新至 `ce0326050dcc`。完整 Git bundle 经本地与服务器验证后将源码 fast-forward；使用 DaoCloud、npmmirror 和阿里云 PyPI 的一次性临时 Dockerfile 构建并切换 `homebuild-log:ce0326050dcc`，无数据库迁移，未创建数据恢复点。新容器 healthy，SQLite 完整性 `ok`、revision `0022_add_due_date_and_record_version`、35 张业务表以及 `192.168.1.17` 的 HTTP/HTTPS 健康接口均通过；Caddy 保留运行，Mihomo inactive，临时 bundle 和构建日志已清理。

- 2026-10-30：Ubuntu Docker 服务更新至 `964de452f8e3`。完整 Git bundle 经本地与服务器验证后将源码 fast-forward；使用 DaoCloud、npmmirror 和阿里云 PyPI 的一次性临时 Dockerfile 构建并切换 `homebuild-log:964de452f8e3`。本次含 `0023_add_ledger_refund_links` 迁移，按小主既有决定未创建恢复备份；迁移仅为 `ledger_details` 增加可空退款归属字段、外键和索引，未推测或改写历史退款。新容器 healthy，SQLite 完整性 `ok`、revision 为0023、字段与索引均存在，35张业务表及 `192.168.1.17` 的 HTTP/HTTPS 健康接口通过；Caddy 保留运行，Mihomo inactive，临时 bundle 和构建日志已清理。

- 2026-11-09：Ubuntu Docker 服务更新至 `c58a042cc7f1`（装修档案管理、表单就地新增及概览最近动态类别胶囊高度修复）。完整 Git bundle 经本地与服务器验证后将源码 fast-forward；使用 DaoCloud、npmmirror 和阿里云 PyPI 的一次性临时 Dockerfile 构建并切换 `homebuild-log:c58a042cc7f1`。本次无 Alembic 迁移，按小主既有决定未创建恢复点；仅重建 app，Caddy 与 HTTPS 证书卷保留。新容器 healthy，SQLite 完整性 `ok`、revision `0023_add_ledger_refund_links`，`192.168.1.17` 的 HTTP/HTTPS 健康接口均返回 200；Mihomo 未启动且最终 inactive，临时 bundle 和构建日志已清理。
- 2026-11-30：Ubuntu 更新至 `ad602d4a2a30`，完整 Git bundle 经两端验证并快进；以 DaoCloud、npmmirror、阿里云 PyPI 构建并切换应用，无迁移、未创建恢复点。容器 healthy，SQLite 完整性 ok、revision 0023，Ubuntu 局域网地址 HTTP/HTTPS 健康接口均为 200；Caddy 保留运行，Mihomo 未开启。真实设备及新功能仍待验收。

- 2026-12-17：Ubuntu 经校验的 Git bundle 快进至 GitHub `ae163ecc9d71`，用 DaoCloud、npmmirror 和阿里云 PyPI 构建并切换应用。无数据库迁移、未创建恢复点，未操作真实档案合并。新容器 healthy，SQLite 完整性 ok、revision 0023；内网 HTTP/HTTPS 健康接口均为 200，HTTPS 通过 Caddy 根证书校验。Caddy 保持运行，Mihomo 未启用。

- 2026-12-21：Ubuntu 经校验的 Git bundle 快进至 GitHub `44435f90e1ff`，通过 DaoCloud、npmmirror 和阿里云 PyPI 构建并切换应用，迁移真实库至 `0024_add_weekly_todos`，建立独立周待办表。按小主此前要求未创建恢复点；旧镜像不能直接用于已升级数据库。新容器 healthy，SQLite 完整性 ok，周待办表结构已核验，内网 HTTP/HTTPS 健康接口均为 200，HTTPS 通过 Caddy 根证书校验；Caddy 运行，Mihomo inactive。

- 2026-12-21：Ubuntu 经校验的 Git bundle 快进至 `9be1aa026d8b`，国内镜像参数构建。周待办支持完成日期与行内编辑，群发标题增加周日期范围，手动真实清单已获 QQ 受理。Windows 和 Ubuntu 隔离克隆验证初始登录、新增周待办及重启持久化。阿里云 PyPI 下载停滞后停止该构建，改用腾讯云 PyPI 一次重试成功；未开启 Mihomo。主应用和独立 QQ 推送均切换为 `homebuild-log:9be1aa026d8b`，沿用 QQ 凭据与去重卷。主应用 healthy、推送容器运行，推送 `--check` 验证配置和正式数据可读且未发消息；SQLite 完整性 ok、revision 0025，内网 HTTP/HTTPS 均返回 200，HTTPS 证书校验通过。本次无迁移，未创建恢复点。

- 2026-12-22：Ubuntu 经校验的 Git bundle 快进至 `13aa27869512`，以 DaoCloud、npmmirror 和腾讯云 PyPI 构建并仅切换主应用。新 QQ Bot 自助接入仍待真实绑定与主动消息验收，因此未导入旧凭据、未开启新调度；独立 QQ 推送容器继续使用 `9be1aa026d8b`，避免中断或双重发送。主应用 healthy，新 Bot 启用数 0；SQLite 完整性 ok、revision 0025，内网 HTTP/HTTPS 健康接口 200，HTTPS 证书校验通过，Mihomo inactive。本次无迁移，未创建恢复点。

- 2026-12-22：Ubuntu 经校验的 Git bundle 快进至 `e63d179b13a0`，用 DaoCloud、npmmirror、腾讯云 PyPI 构建并仅更新主应用。QQ 指令代码已上线，旧配置启动时补列。绑定私聊或绑定群内 @Bot 可通过 `/待办` 查询全部未完成周待办，扩展入口见 `backend/app/qq_bot_commands.py` 和 `docs/qq-bot.md`。QQ 相关 16 项模拟回归、Ruff、前端类型检查和生产构建通过。新指令和新推送开关均保持关闭；独立推送仍运行旧镜像 `9be1aa026d8b`。主应用 healthy，SQLite 完整性 ok、revision 0025，内网 HTTP/HTTPS 健康接口 200，HTTPS 证书校验通过，Mihomo inactive。本次无迁移，未创建恢复点；真实 QQ 指令待验收。

- 2026-12-23：Ubuntu 经两端校验的 Git bundle 快进至 GitHub `fd78578cbf5a`，以 DaoCloud 基础镜像、npmmirror、腾讯云 PyPI 构建并仅切换主应用 `homebuild-log:fd78578cbf5a`。新容器 healthy，SQLite 完整性 ok、revision `0025_weekly_todo_completed_at`，局域网 HTTP/HTTPS 健康接口均返回 200，HTTPS 证书校验通过。旧 QQ 推送继续运行 `9be1aa026d8b`，新 Bot 推送和指令均未启用；Caddy 保持运行。未启用 Mihomo、未创建恢复点，临时传输包及构建日志已清理。本次无新迁移；真实设备功能和 QQ 指令仍待验收。

- 2026-12-23：停用并删除 Ubuntu 独立 QQ 推送容器。旧记录含一次 21:00 历史档次，核对全部 4 条后通过主应用存储接口导入原群配置和记录，启用内置定时推送和指令。用户确认主动消息与群内 /待办 回复均实收。仓库移除独立入口、Compose 和迁移工具。

- 2026-12-23：核对内置 QQ Bot 凭据、群目标及四条发送记录与旧服务一致后，删除 Ubuntu 旧凭据、绑定测试文件、独立 Compose 和环境文件、旧状态卷及 6 个 QQ 测试镜像。主应用未重启，推送和指令仍开启，数据库完整性和 HTTPS 健康检查通过。

- 2026-12-24：Ubuntu 从基线 `1f90ca08c2da` 和小主确认的待办补丁隔离构建 `homebuild-log:qq-todos-e3ff5f34dad2`，仅切换主应用，无迁移。停写归档 `deploy/.deployment-backups/local-data-pre-qq-todos-e3ff5f34dad2-20261224T010343Z.tar.gz` 通过 SHA-256 和顶层目录校验，`.last-upgrade` 配对上一版镜像。健康、HTTPS、SQLite 完整性和外键通过后恢复原群的定时推送，未发测试消息。

- 2026-12-24：Ubuntu 切换账本查询版 `homebuild-log:ledger-b74b598e8288`，保留原群待办和指令。停写归档 `deploy/.deployment-backups/local-data-pre-ledger-b74b598e8288-20261224T011842Z.tar.gz` 通过 SHA-256 和顶层目录校验，`.last-upgrade` 配对 `homebuild-log:qq-todos-e3ff5f34dad2`。无迁移，180 条正式记录、85 条账目、13 条周待办切换前后数量一致，健康、HTTPS、SQLite 完整性和外键通过。三种账本范围实调 MiMo 后用正式数据只读生成回复预览，未试发 QQ。

- 2026-12-24：09:30 原群定时待办获 QQ 受理后，Ubuntu 从原账本镜像增量切换至 `homebuild-log:qq-ledger-e9a16775fd7f`，启用绑定群 `/查账 <问题>`，回复首行显示净支出。停写归档 `deploy/.deployment-backups/local-data-pre-qq-ledger-e9a16775fd7f-20261224T013020Z.tar.gz` 通过 SHA-256 和顶层目录校验，`.last-upgrade` 配对 `homebuild-log:ledger-b74b598e8288`。未迁移，健康、HTTPS、SQLite 完整性和外键通过。原群查账在正式容器用模拟发送验证，未手动发送 QQ 测试消息。下一档定时待办为北京时间 19:30。

- 2026-12-24：Ubuntu 增量切换 `homebuild-log:qq-ledger-total-5a932e76acaf`。只发 `/查账` 直接读总账，带问题保持原查询入口。停写归档 `deploy/.deployment-backups/local-data-pre-qq-ledger-total-5a932e76acaf-20261224T014911Z.tar.gz` 通过校验，`.last-upgrade` 配对上一版 `homebuild-log:qq-ledger-e9a16775fd7f`。无迁移，健康、HTTPS、SQLite 完整性和外键通过。用只读正式账本及模拟 QQ 验证两个入口，原群待办下一档仍为北京时间 19:30。

- 2026-12-24：排查原群 QQ 指令无回复。正式容器 healthy、指令开关开启、网关显示已就绪；真机事件为全量群消息 `GROUP_MESSAGE_CREATE`，旧网关只接受 `GROUP_AT_MESSAGE_CREATE`，导致所有 @ 指令被静默忽略。`backend/app/qq_bot_gateway.py` 兼容全量事件：要求 `mentions[].is_you` 为真、忽略机器人作者、去除 `<@member_openid>` 前缀后复用原指令分支。最终镜像 `homebuild-log:qq-group-events-ecbebd88add6`，临时内容诊断日志已移除。小主在原群用真实 @ 验证 `/待办`、`/查账` 均收到回复，日志确认入站与 QQ 回复受理；23 项 QQ 相关模拟回归通过。手输 `@昵称` 的非真 @ 消息按设计忽略。

- 2026-12-24：QQ 网关门控合并优化并上线 `homebuild-log:qq-gateway-opt-f4c55ddcef1c`（healthy，revision 0025 不变）。`qq_bot_gateway._message` 先按事件类型分流，全量事件用 for 循环检查 `mentions[].is_you`，用一次 `re.match` 替代先 `lstrip` 再 `sub`，避免多份中间字符串。7 组交替对照：门控 1.09～1.99 倍（全量非 @ 371.5→224.0 ns，全量真 @ 待办 1743.9→1384.8 ns，几何平均 1.40 倍）；计入 `json.loads` 后整段约 1.02～1.09 倍。结果保留内存 128.9 B/次不变，全量真 @ 单次瞬态峰值 1382→1214 B（约 -12%）。**10 倍目标未达成**：门控本身是亚微秒级，且全量路径中 JSON 解码约占 77～95%，纯 Python 门控优化无法带来整段 10 倍提升。37 项相关测试、Ruff、126 万组优化前后等价输入对照通过；上线后未再次实发 QQ。

- 2026-12-24：上线查账扩展镜像 `homebuild-log:qq-ledger-scope-ea97fd8a9f7b`。从本地工作树打包 363 个源码文件为构建快照，在 Ubuntu 隔离目录构建；镜像内导入确认新条件字段与六类提示均存在。按小主确认不创建数据备份，更新 `.env` 后重建 app 容器并用现有 Caddy；旧镜像 `homebuild-log:qq-gateway-opt-f4c55ddcef1c` 删除，临时构建目录与传输包清理。切换前后 records 182、weekly_todos 13，revision 0025，SQLite 完整性 `ok`、外键异常 0；HTTP 200，HTTPS 经 Caddy 本地根证书校验 200（系统默认信任库未装该根证书，curl 严格校验失败），QQ 网关日志为已就绪。线上真实 MiMo 只读解析「所有账单中低于20元的账单有哪些？」得到 `amount_max_minor=1999`、命中 12 笔，回复含「金额 ≤ ¥19.99」且首行净支出；对比问题返回新的 `unsupported_comparison` 提示。未代发 QQ，原群实收待小主验证。
