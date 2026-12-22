# HomeBuild Log Ubuntu 离线部署

如果机器可以联网并持有完整源码，只需要本地构建镜像和启动容器，请使用 [Docker 本地快速部署](README-DOCKER-QUICKSTART.md)。本文只说明带镜像归档和校验文件的离线部署。

## 前置条件

- Ubuntu。
- 已安装 Docker Engine、Docker Compose v2、Python 3 和 `flock`（Ubuntu 的 util-linux 包）。Python 仅使用标准库读取离线镜像清单。
- 当前 Docker 基线默认只监听 `127.0.0.1:8000`，不提供公网、HTTPS 或 Tailscale。

## 在 Windows 制作离线包

在已启动 Docker Desktop 的电脑上，从干净的项目根目录运行 `.\scripts\build-offline-bundle.ps1`。脚本使用当前提交的前 12 位作为镜像标签，生成目录位于 `.local-artifacts/`。如需打包未提交代码，用 `-ImageTag homebuild-log:trial-01` 指定独立版本。已存在的输出目录会阻止重复打包。

在输出目录的 `BUILD-METADATA.json` 中查看 `image`，首次部署使用包内生成的 `.env`。业务数据需要单独导出。

## 首次部署

1. 把整个离线包复制到 `/opt/homebuild-log`。
2. 如需从 Windows 访问，在 `.env` 中把 `HOMEBUILD_BIND_ADDRESS` 改为 Ubuntu 的家庭局域网地址；不要填写 `0.0.0.0`。
3. 执行：

   ```bash
   cd /opt/homebuild-log
   sudo chmod +x ./*.sh
   sudo ./deploy.sh
   ```

4. 本机浏览器访问 `http://127.0.0.1:8000`。首次启动生成的管理员密码可通过 `sudo docker compose logs app` 查看，随后应妥善保存。

## 真实数据迁移

先在 Windows 停止 HomeBuild Log，再运行项目中的数据导出脚本。把生成的 `.tar.gz` 和 `.sha256` 一并复制到 Ubuntu，在首次启动前执行：

```bash
cd /opt/homebuild-log
sudo ./import-data.sh /路径/homebuild-data-时间.tar.gz
sudo ./deploy.sh
```

数据包包含管理员密钥、AI 配置和附件，应使用可信移动介质并限制文件读取权限。

## 验证、升级和回退

- 健康复查：`sudo ./verify.sh`
- 查看状态：`sudo docker compose --env-file .env ps`
- 查看日志：`sudo docker compose --env-file .env logs --tail 100 app`

### 升级已运行的应用

1. 从新包复制镜像归档、`SHA256SUMS`、`offline.sh`、`upgrade.sh`、`rollback.sh` 和 `verify.sh` 到现有部署目录。保留服务器的 `.env`、`.local-data` 和现有 Compose 项目。先核对新旧标签不同，并确认有空间存放完整数据副本。
2. 在部署目录执行 `sudo sh ./upgrade.sh homebuild-log:新版本`，将最后一个参数替换为新包的 `image`。脚本在停服前核对当前容器、归档校验和与包内镜像标签，加载镜像后仅停止 app。备份通过校验并写入 `.last-upgrade` 后才切换版本。
3. 看到“升级完成”后复查登录、记录和附件。启用 HTTPS 的实例还要复查 443。当前恢复点位于 `.deployment-backups/`，保留它及对应旧镜像，直到新版本验收完成。

### 升级中断

- 切换前失败时，核对 `.env` 仍为原版本。若 app 已停且尚未自动恢复，运行 `sudo docker compose --env-file .env up -d --no-build --no-deps app`，再执行健康复查。
- 切换后失败时，核对 `.last-upgrade` 中的 `new_image` 与当前 `.env` 一致，`previous_image` 和 `backup_path` 指向本次升级前的镜像和数据。执行 `sudo sh ./rollback.sh`，确认后输入 `RESTORE`。脚本先解包校验，再停服切换目录，回退前的数据留在屏幕提示的 `failed-data` 目录中。核对数据及健康状态后再恢复写入。
