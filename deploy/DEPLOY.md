# 服务器部署：先让网页可访问

此包包含已编译的 H5 网页和 FastAPI 后端，网页请求相对地址 `/api`。服务器只需运行 Python 后端，不需要 Node.js，不需要微信 AppID。

## 方案 A：Linux + Docker Compose

先确认服务器安装了 Docker 和 Compose 插件：

```sh
docker --version
docker compose version
```

把 `family-table-web.tar.gz` 上传到服务器，在计划存放项目的位置执行：

```sh
tar -xzf family-table-web.tar.gz
cd family-table-web
docker compose up -d --build
docker compose ps
curl --fail http://127.0.0.1:8080/api/health
```

最后一个命令应返回 `{"status":"ok"}`。云服务器安全组和系统防火墙需要允许 TCP 8080。外部访问 `http://服务器公网IP:8080`。如果 8080 已占用，将 compose.yaml 的 `8080:8000` 左侧改为其他空闲端口。

页面点击「开启本地体验」即可连接服务器创建体验账号；这里的“本地”是开发版文案，业务数据实际存放在服务器。创建家庭时可勾选导入示例菜谱和冰箱食材。

常用命令：

```sh
docker compose logs --tail=100 app
docker compose restart app
docker compose stop
```

数据库保存在 Docker 命名卷 `family_data`，重建容器不会删除数据。不要执行 `docker compose down -v`，它会删除该项目的数据卷。这里采用单进程服务和 SQLite，适合先验证小规模体验。

## 方案 B：已有 Python 3.12，无 Docker

在服务器解压并进入 `family-table-web` 后：

```sh
python3 --version
python3 -m venv .venv
.venv/bin/pip install -r deploy/requirements.txt
mkdir -p data
DATABASE_PATH="$PWD/data/family.sqlite" ENABLE_DEMO=1 \
  .venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8080 --workers 1
```

这是前台测试命令，关闭终端就会停止。确认可访问后再按服务器系统配置 systemd/宝塔进程管理，避免直接依赖 SSH 会话。若 venv 不存在，需要先安装对应系统的 Python venv 包；不同系统命令不同。

## 从电脑上传

将用户名、IP、目录替换为你的实际值，不要直接照抄占位符：

```sh
scp /Users/admin/family-table/release/family-table-web.tar.gz 用户名@服务器公网IP:~/
ssh 用户名@服务器公网IP
```

可以使用自己的 SSH 工具或宝塔文件管理上传。无需提供服务器密码给助手。

## 排查顺序

1. 服务器自身 `curl http://127.0.0.1:8080/api/health` 失败：检查容器日志或 Python 启动日志。
2. 服务器自身成功，但外部访问失败：检查公网 IP、云安全组和系统防火墙的 TCP 8080 入站规则。
3. 网页打开但操作失败：确认 `/api/health` 也可访问；网页应部署在域名根目录，而不是 `/family/` 子目录。
4. 浏览器打不开 `https://IP:8080`：本轮只配置 HTTP，请使用 `http://IP:8080`。

## 本轮边界

这次先部署体验版验证网页和 API。体验登录会创建新账号，现有登录凭据保存在浏览器；退出或清理浏览器数据后不能通过固定账号密码找回，不适合直接当正式家庭账号使用。首次使用先录入测试数据。

正式长期使用的下一步是配置域名和 HTTPS，并补充可重复登录的网页账号机制。HTTP 阶段建议将安全组入站来源限制为自己的测试公网 IP。微信原生分享和登录不属于本轮网页访问验收。
