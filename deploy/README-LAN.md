# HomeBuild Log 局域网 HTTP 访问与回退

如需在浏览器中使用麦克风，请按 [内网 HTTPS 部署步骤](README-HTTPS-LAN.md) 增加可信 HTTPS 入口；下文保留原 HTTP 局域网部署与回退操作。

下文以 Ubuntu 地址 `192.168.1.17` 和家庭网段 `192.168.1.0/24` 为例，请在配置和命令中一并替换为实际值。不要在路由器上配置公网端口映射。

## 修改 `.env`

在仓库的 `deploy` 目录执行，记下输出的备份路径：

```bash
backup=$(mktemp "$HOME/homebuild-env-before-lan.XXXXXX") && sudo cat .env > "$backup" && echo "$backup"
```

把 `.env` 中的监听配置改为：

```dotenv
HOMEBUILD_BIND_ADDRESS=192.168.1.17
HOMEBUILD_PORT=8000
```

使用现有镜像重新创建容器，不需要重新构建：

```bash
sudo docker compose --env-file .env up --detach --no-build app
```

## 防火墙与验证

只为家庭网段添加 8000/TCP 规则：

```bash
sudo ufw allow from 192.168.1.0/24 to 192.168.1.17 port 8000 proto tcp comment 'HomeBuild Log LAN'
sudo ufw status
```

如果 UFW 显示“不活动”，规则只会被保存而不会生效。不要在远程会话中直接启用 UFW；应先检查 SSH、Tailscale 和其他现有服务的放行规则，避免锁住远程连接。

```bash
sudo docker compose --env-file .env ps
ss -lnt '( sport = :8000 )'
curl http://192.168.1.17:8000/api/v1/health
sudo sh ./verify.sh
```

手机、Windows 和 Ubuntu 本机统一访问：

```text
http://192.168.1.17:8000
```

绑定局域网地址后，Ubuntu 的 `http://127.0.0.1:8000` 不再可用。手机必须连接同一家庭网络；访客网络或 AP 隔离可能阻止访问。

## 回退

对照备份，仅将当前 `.env` 中的 `HOMEBUILD_BIND_ADDRESS` 改回 `127.0.0.1`。若已添加下方对应的 UFW 规则，先删除规则，再重新创建容器并验证：

```bash
sudo ufw delete allow from 192.168.1.0/24 to 192.168.1.17 port 8000 proto tcp
sudo docker compose --env-file .env up --detach --no-build app
sudo sh ./verify.sh
```
