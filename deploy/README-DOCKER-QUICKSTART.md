# Ubuntu Docker 快速启动

需要 Git、已运行的 Docker Engine 和 Docker Compose v2。

```sh
git clone https://github.com/827238158/HomeBuild-Log.git
cd HomeBuild-Log
sudo sh deploy/quick-start.sh
```

脚本从当前 Git 提交构建镜像，创建 `deploy/.env` 和数据目录，并在应用健康后打印访问地址和首次密码的查看命令。默认访问 http://127.0.0.1:8000。首次构建会下载基础镜像和锁定的 Python、npm 依赖。国内镜像同步较慢时，可通过 `HOMEBUILD_BASE_IMAGE_PREFIX`、`HOMEBUILD_PIP_INDEX_URL` 和 `HOMEBUILD_NPM_REGISTRY` 指定其他已验证的来源。使用 Docker Hub 官方基础镜像时，传入空的 `HOMEBUILD_BASE_IMAGE_PREFIX=`。

## 登录远程 Ubuntu

在自己的电脑运行以下命令，保持终端打开，再用本机浏览器访问 http://127.0.0.1:8000。

```sh
ssh -N -L 8000:127.0.0.1:8000 用户名@Ubuntu地址
```

## 启停和日志

在仓库的 `deploy` 目录执行：

```sh
sudo docker compose --env-file .env ps
sudo docker compose --env-file .env logs --tail 100 app
sudo docker compose --env-file .env stop app
sudo docker compose --env-file .env up --detach app
```

SQLite、附件和管理员配置都保存在 `deploy/.local-data/`。更新前保留可验证的数据副本。快速启动可重试相同版本，已有部署切换版本按 [源码更新流程](../memory/RUNBOOK.md#源码更新的默认路径) 操作。

QQ Bot 已内置在主应用中。登录后打开「维护 → QQ Bot」，保存凭据、绑定群聊或私聊并发送测试消息，再按需开启 QQ 指令和周待办推送。

其他可选配置见 [内网 HTTPS](README-HTTPS-LAN.md) 和 [离线部署](README-UBUNTU.md)。
