# Runbook

第一次使用请从 [README 快速开始](../README.md#快速开始) 选择平台。需要手动启动、检查或部署时，按下面的场景进入。

## Windows 本地启动

### 快速试用

1. 准备 Python 3.13 和 Node.js 24（含 npm），在仓库根目录运行 `.\HomeBuild-Log.cmd`。
2. 首次启动按提示确认安装锁定依赖。启动器使用项目 `.venv` 和 `frontend/node_modules`，并自动执行数据库迁移。
3. 服务就绪后，浏览器会打开 `http://127.0.0.1:5173`。首次登录使用后端日志窗口显示的管理员密码。

- `.\HomeBuild-Log.cmd Menu` 打开控制菜单，`.\HomeBuild-Log.cmd Stop` 停止由项目启动的进程。
- 已有环境可指定 `.\HomeBuild-Log.cmd -PythonPath "你的 Python 路径"`，或设置 `HOMEBUILD_PYTHON`。启动器检查该环境的依赖，如缺少依赖，用同一解释器执行 `python -m pip install -r backend/requirements.lock`。
- 若默认镜像尚未同步所需版本，可设置 `HOMEBUILD_PIP_INDEX_URL` 或 `HOMEBUILD_NPM_REGISTRY` 后重试。端口占用提示出现时，先识别占用进程。

### 手动开发

在 Windows 11 上分别启动前后端。以下后端命令使用本项目已有的 Conda `homebuild-log`（Python 3.13）。首次准备依赖参见[后端安装与检查](#后端安装与检查)和[前端安装与检查](#前端安装与检查)；安装前确认解释器和 pip 属于同一环境。运行数据位于项目根目录 `.local-data/`。

1. 在仓库根目录打开 PowerShell，迁移成功后启动后端。

   ```powershell
   Set-Location backend
   D:\Anaconda\envs\homebuild-log\python.exe -m alembic -c alembic.ini upgrade head
   if ($LASTEXITCODE -eq 0) {
       $env:PYTHONUTF8 = '1'
       D:\Anaconda\envs\homebuild-log\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   }
   ```

2. 在仓库根目录另开一个 PowerShell，启动前端。

   ```powershell
   Set-Location frontend
   npm run dev
   ```

3. 打开 `http://127.0.0.1:5173`。后端健康检查在 `http://127.0.0.1:8000/api/v1/health`，OpenAPI 在 `http://127.0.0.1:8000/docs`。

## 后端安装与检查

```powershell
Set-Location backend
D:\Anaconda\envs\homebuild-log\python.exe -m pip install -r requirements.lock
D:\Anaconda\envs\homebuild-log\python.exe -m pip install -e . --no-deps
D:\Anaconda\envs\homebuild-log\python.exe -m alembic -c alembic.ini upgrade head
D:\Anaconda\envs\homebuild-log\python.exe -m ruff check . --no-cache
D:\Anaconda\envs\homebuild-log\python.exe -m pytest
```

## 前端安装与检查

```powershell
Set-Location frontend
npm ci
npm run lint
npm run test
npm run build
npm audit
```

## Windows 沙箱测试临时目录

若 pytest 或 Vite 因默认 TEMP 拒绝访问，在项目根目录的独立 PowerShell 窗口执行以下命令，再进入 backend 或 frontend 运行测试。关闭窗口后环境变量自动恢复。

```powershell
$env:TEMP = Join-Path (Get-Location) ".local-artifacts/test-temp/$PID"
$env:TMP = $env:TEMP
New-Item -ItemType Directory -Force $env:TEMP | Out-Null
```

后端测试通过 `tests.runtime.temporary_root()` 创建的目录随用例释放。pytest 的 `tmp_path` 默认只保留失败用例的目录，复跑前先提取所需的失败信息。迁移测试只使用临时数据库。

隔离 Edge 与本机 Vite 在沙箱内无法启动或响应时，按 Codex 审批机制运行同一模拟验收，服务只绑定 `127.0.0.1`，验证后关闭。清理时仅移除自己创建且已释放的测试目录，保留业务数据、导出与恢复资料。

## AI 配置

AI 默认关闭。环境变量优先于 `.local-data/config/secrets.json`。

```powershell
$env:DEEPSEEK_API_KEY = "你的 DeepSeek Key"
$env:MIMO_API_KEY = "你的 MiMo Key"
```

未配置任何 Key 时服务仍应正常启动，`auto` 模式使用本地规则。

## QQ 周待办推送

使用「维护 → QQ Bot」配置私聊、群聊或开发新通知时，见 [QQ Bot 使用与开发指南](../docs/qq-bot.md)。以下命令用于维护旧版独立 Compose 推送服务。升级已有旧服务时，按[接续旧 Ubuntu 推送](../docs/qq-bot.md#接续旧-ubuntu-推送)操作。

### 旧版独立推送配置

1. 先启动 Ubuntu 主应用，确认本机已有包含推送模块的主应用镜像，业务数据库已迁移到 `0025` 或更新版本。
2. 准备 `~/.config/homebuild-qq/credentials.json`，填写 `appId`、`appSecret`、`recipient`。群发填写目标群标识并设置 `"recipientKind": "group"`，由群主开启主动发言。凭据目录和文件权限分别设为 `0700` 和 `0640`。
3. 在 `~/.local/share/homebuild-qq/push.env` 中设置 `HOMEBUILD_QQ_IMAGE`（本机镜像名）、`HOMEBUILD_QQ_DATABASE_DIR`（SQLite 所在目录的绝对路径）、`HOMEBUILD_QQ_CONFIG_GID`（凭据文件的宿主组 ID）。凭据放在其他位置时，再设置 `HOMEBUILD_QQ_CREDENTIALS_FILE` 为绝对路径。Compose 只读挂载数据库和凭据，独立卷保存推送档次登记。
4. 从仓库根目录执行预检，成功后启动并查看状态。预检只验证本地配置和数据可读性、显示数量和下次计划。启动后会在计划档次向配置的目标发送消息。

   ```sh
   qq_dir="$HOME/.local/share/homebuild-qq"
   docker compose --env-file "$qq_dir/push.env" --project-name homebuild-qq --file deploy/compose.qq.yaml run --rm --no-deps -T weekly-todo-push --check &&
   docker compose --env-file "$qq_dir/push.env" --project-name homebuild-qq --file deploy/compose.qq.yaml up -d weekly-todo-push &&
   docker compose --env-file "$qq_dir/push.env" --project-name homebuild-qq --file deploy/compose.qq.yaml ps
   ```

### 查看现有群发服务

在现有部署机上使用已配置的 `push.group.env` 和 `compose.group.yaml`，依次查看状态、近期日志，或单独运行预检。以下命令均不会发送消息。

```sh
qq_dir="$HOME/.local/share/homebuild-qq"
docker compose --env-file "$qq_dir/push.group.env" --project-name homebuild-qq --file "$qq_dir/compose.group.yaml" ps
docker compose --env-file "$qq_dir/push.group.env" --project-name homebuild-qq --file "$qq_dir/compose.group.yaml" logs --tail 20 weekly-todo-push
docker compose --env-file "$qq_dir/push.group.env" --project-name homebuild-qq --file "$qq_dir/compose.group.yaml" run --rm --no-deps -T weekly-todo-push --check
```

若恢复到 `0025` 之前的数据库，先停止该推送服务。

### Windows 本地预检

Windows 可在 `backend` 目录用同一个项目解释器运行 `python -m app.weekly_todo_push --check --db <临时数据库> --config <含占位值的JSON>`。临时数据库需迁移到当前 head。

## Docker 部署

部署形态为 Ubuntu 26.04、8G 笔记本上的单应用 Docker Compose；最近确认的运行状态、镜像和待验收事项只维护在 `memory/CURRENT.md`：

- 当前 Ubuntu 验证目录：`/home/pawel/workspace/HomeBuild-Log`。
- Compose 文件：`deploy/compose.yaml`。
- 容器入口：`docker/entrypoint.sh`。
- Ubuntu 部署脚本：`deploy/deploy.sh`。
- Ubuntu 验证脚本：`deploy/verify.sh`。
- Ubuntu 升级脚本：`deploy/upgrade.sh`。
- Ubuntu 回退脚本：`deploy/rollback.sh`。
- 真实数据导入脚本：`deploy/import-data.sh`。
- 可选内网 HTTPS：`deploy/README-HTTPS-LAN.md`；Caddy CA 卷必须持久化并在更新应用时保留。

Windows 生成离线包：

```powershell
.\scripts\build-offline-bundle.ps1
```

停止本地写入后导出真实数据：

```powershell
.\scripts\export-data.ps1
```

当前电脑未安装 Docker 或 WSL 时，不要声称镜像已构建或 Ubuntu 已验收。

### 源码更新的默认路径

- 先核对目标提交、工作树和迁移差异，再选择数据恢复方案；过去某次未创建恢复点不代表以后默认跳过备份。
- GitHub 先做有超时的连通性检查；直连失败才使用临时代理。代理也失败时，按 PITFALLS 的 Git bundle 条目处理。临时传输包放入 `.local-artifacts/deploy-transfer/`，确认目标提交已接收后清理。
- 构建优先使用 DaoCloud 基础镜像、npmmirror 和可提供锁定版本的国内 PyPI。使用 Dockerfile 的 `NODE_IMAGE`、`PYTHON_IMAGE`、`NPM_REGISTRY`、`PIP_INDEX_URL` 构建参数，基础镜像版本与 Dockerfile 保持一致。镜像标签取目标提交的 12 位短 SHA，并传入 `APP_VERSION`。
- 镜像构建完成后再按已确认的恢复方案切换 Compose；验证容器目标标签、健康、数据库 revision、数据完整性及访问情况，结束时清理临时代理。
- HTTPS 环境的手工源码更新：停写后从 `deploy` 目录把整个 `.local-data` 作为顶层目录归档（`tar -czf <备份路径> .local-data`），校验 SHA-256、归档可读性及首项为 `.local-data/`；更新 `.env` 镜像标签，用 `docker compose --profile https --env-file .env up --detach --no-build --no-deps app` 切换，比较前后数据库完整性和数量，再验证 443。验收后让 `.last-upgrade` 配对直接上一版镜像和本次升级前归档，保留 CA 卷。真正使用 `sudo sh ./rollback.sh` 前还需确认当前数据备份；本轮仅验证脚本语法与恢复点结构，未演练破坏性恢复。
- 若本次含 Alembic 迁移，数据计数比较不得包含 `alembic_version`：应单独断言新 revision 等于目标值，再比较业务表和附件。新 revision 已写入后，旧镜像通常无法启动；不能把“自动切回旧镜像”当作迁移失败的恢复方案，应先从本次 `.local-data` 归档恢复数据，再使用兼容镜像。
- 离线升级使用含 `SHA256SUMS` 的镜像包，随包更新 `offline.sh` 和启停脚本。按[离线升级与恢复](../deploy/README-UBUNTU.md#升级已运行的应用)核对标签及恢复点。

### Docker Hub 代理构建备选

仅当确实需要通过代理访问 Docker Hub 时使用下面的命令。它是构建备选，不包含真实数据容器切换；`mihomo_on/off` 仅适用于已加载这些函数的交互 shell，非交互 SSH 见 PITFALLS。Buildx 客户端和构建步骤均需代理：

```bash
source ~/.bashrc
mihomo_on
cd /home/pawel/workspace/HomeBuild-Log
target_tag="$(git rev-parse --short=12 HEAD)"
sudo env \
  HTTP_PROXY=http://127.0.0.1:7890 \
  HTTPS_PROXY=http://127.0.0.1:7890 \
  ALL_PROXY=socks5://127.0.0.1:7890 \
  NO_PROXY=localhost,127.0.0.1,registry.npmjs.org,.npmjs.org \
  docker build --pull=false --network=host \
  --build-arg HTTP_PROXY=http://127.0.0.1:7890 \
  --build-arg HTTPS_PROXY=http://127.0.0.1:7890 \
  --build-arg NO_PROXY=localhost,127.0.0.1,registry.npmjs.org,.npmjs.org \
  --build-arg APP_VERSION="$target_tag" \
  --tag "homebuild-log:$target_tag" .
mihomo_off
```

### 首次空数据初始化

仅新环境执行；已有真实数据时使用更新流程：

```bash
cd /home/pawel/workspace/HomeBuild-Log/deploy
cp .env.example .env
chmod 600 .env
sudo install -d -m 0750 .local-data
sudo chown 10001:10001 .local-data
sudo docker compose --env-file .env up --detach
sudo sh ./verify.sh
```

默认配置访问 `http://127.0.0.1:8000`；局域网绑定配置见 `deploy/README-LAN.md`。可选内网 HTTPS 的镜像准备、证书信任、并行切换与回退见 `deploy/README-HTTPS-LAN.md`；是否已部署以 `memory/CURRENT.md` 为准。已验证过的镜像准备方式是在用户明确授权代下载后，经 `docker.m.daocloud.io/library/caddy:2.11.4-alpine` 拉取并标记为 `caddy:2.11.4-alpine`，再按文档校验摘要和启动；今后仍须核对镜像来源和版本。

## 迁移规则

- 源码迁移 head 以 `alembic heads` 为准。0025 接在 0024 之后，为周待办记录实际完成时间，历史已完成但无法确认时间的记录留空。实际部署 revision 先核对 CURRENT 与数据库。
- 正式记录编辑要求读取版本，含本轮改动的前后端必须配套更新。旧客户端缺少版本会拒绝保存；上线后刷新页面并重新打开编辑，先保留未保存草稿。
- 后端 pytest 默认共用 `tests/.tmp`。并行时为每次运行指定独立空目录，如在 backend 下使用 `--basetemp=tests/.runtime/run-$PID`。pytest 会清空指定目录，禁止指向共享根目录或已有业务数据的目录。

- 数据库迁移先读 `backend/migrations/README.md`。
- 新增迁移通常只需要读取当前 head 和待新增迁移。
- 不要批量读取历史迁移；只有升级链、降级链或历史数据兼容失败时才沿依赖追溯。
- Alembic 失败时不得继续启动应用。

## 安全

- 不要把密钥、令牌、完整票据、个人联系方式或原始敏感内容写入日志和 Markdown。
- Compose 默认只允许 Ubuntu 本机访问；真实数据部署机已显式绑定 `192.168.1.17:8000`，不要改为 `0.0.0.0`，也不要配置公网端口映射。
- 防火墙状态必须现场确认。启用 UFW 前必须先核对 SSH、Tailscale 和其他服务规则，避免远程失联。
- 当前 Docker 基线不引入公网、Tailscale、Nginx、独立前端容器或镜像仓库；内网 HTTPS 使用可选 Caddy profile，仍须逐台信任内网 CA 后验收。

## Codex 项目 Hooks

- 配置：`.codex/hooks.json`；脚本：`.codex/hooks/`。
- `UserPromptSubmit` 按 `.codex/hooks/memory_routes.json` 检索；`PostToolUse` 仅采集具有明确失败状态的匿名类型与指纹。记忆 `Stop` Hook 清理本轮临时状态后直接放行。记忆核对在最终答复前按 `AGENTS.md` 完成。
- 不再扫描或哈希整个工作区，不根据提示词或文档中的报错文字要求归档。没有实际复用价值时无需更新记忆。
- 项目 Hook 使用 Windows base Python；应用后端继续使用本手册的项目环境。当前 Hook 命令为本机绝对路径，迁移主机/克隆目录时须重配并重新审查。
- Hook 不自动修改记忆文件，也不保存完整命令、参数或工具日志。
- 项目首次启用或 Hook 内容改变后，在 Codex 中使用 `/hooks` 审查并信任当前定义。
- 回归测试：

```powershell
D:\Anaconda\python.exe -X utf8 -B -m unittest discover -s .codex\hooks -p "test_*.py" -v
```

项目 Hook 已做有意的本地精简；技能安装器 `--check` 比较的是模板一致性，可能报告差异，不等同于运行测试失败。不要为消除模板差异直接覆盖本地实现。

## Impeccable UI 工具

项目接入、已验证命令和引擎迁移步骤见 docs/impeccable.md。Windows 从根目录运行 scripts/impeccable.cmd context、hooks status、detect；引擎缓存固定在 .local-artifacts/impeccable，不自动下载。更新 Hook 后按 Codex 提示核对信任，保留现有记忆 Hook。
