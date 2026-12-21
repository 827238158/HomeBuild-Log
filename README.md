# HomeBuild Log

记录装修过程中的待办、费用、尺寸、决策和调研，随时按空间、主题或关键词查找。数据库与附件保存在运行设备上。

## 快速开始

先克隆仓库，然后在项目目录执行对应的启动命令。

```sh
git clone https://github.com/827238158/HomeBuild-Log.git
cd HomeBuild-Log
```

| 环境 | 准备 | 启动 | 页面 |
| --- | --- | --- | --- |
| Windows PowerShell | Python 3.13、Node.js 24（含 npm） | `.\HomeBuild-Log.cmd` | http://127.0.0.1:5173 |
| Ubuntu | Docker Engine、Docker Compose v2 | `sudo sh deploy/quick-start.sh` | http://127.0.0.1:8000 |

Windows 首次启动会询问是否安装项目依赖，并在服务就绪后打开浏览器。Ubuntu 首次启动会构建镜像。远程服务器请按 Docker 手册通过 SSH 隧道访问。

**第一次登录**请使用随机管理员密码。Windows 在后端日志窗口查看，Ubuntu 按启动脚本打印的日志命令查看。登录后可以打开「周待办」添加第一项，或从「随手记」记录施工情况。AI 和 QQ 均为可选配置。

## 界面预览

<p align="center">
  <img src="界面预览1.png" alt="手机端装修概览" width="320">
  <img src="界面预览2.png" alt="手机端功能导航" width="320">
</p>

## 手册

- [Windows 启停、依赖和常见问题](memory/RUNBOOK.md#windows-本地启动)
- [Docker 启停、远程访问和数据位置](deploy/README-DOCKER-QUICKSTART.md)
- [内网 HTTPS](deploy/README-HTTPS-LAN.md) · [离线部署](deploy/README-UBUNTU.md) · [QQ 周待办推送](memory/RUNBOOK.md#qq-周待办推送)
