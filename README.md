# 学生任务管理系统（容器化部署）

一个基于 Flask + SQLite 的简易 Web 应用，支持用户注册登录、任务增删改查、状态流转与分类筛选。用于《云计算技术基础》期末 Docker 容器化部署课题，同时用于 IaaS / PaaS 部署对比作业。

## 一、本地直接运行

```bash
pip install -r requirements.txt
python app.py
# 浏览器访问 http://127.0.0.1:8000
# 演示账号：demo / demo123456
```

首次启动自动创建 `data/taskmanager.db` 并写入演示数据。

## 二、Docker 单容器运行

```bash
docker build -t taskmanager:1.0 .
docker run -d --name taskmanager \
  -p 8000:8000 \
  -v taskdata:/data \
  -e SECRET_KEY=请替换为随机字符串 \
  taskmanager:1.0
```

- 数据库文件位于容器内 `/data/taskmanager.db`，通过命名卷 `taskdata` 持久化。
- 健康检查：`GET /health` 返回 `{"status":"ok",...}`。

## 三、Docker Compose + Nginx 编排

```bash
docker compose up -d --build
# 浏览器访问 http://宿主机IP:8080
```

编排包含两个服务：

| 服务 | 镜像 | 作用 | 端口 |
|---|---|---|---|
| nginx | nginx:1.27-alpine | 反向代理、统一入口 | 宿主机 8080 -> 容器 80 |
| web | taskmanager:1.0（本地构建） | Gunicorn + Flask 应用 | 仅内网 8000 |

`web` 通过自定义网络以服务名 `web` 被 Nginx 访问；`depends_on` 配合健康检查保证应用就绪后再接入流量。

常用命令：

```bash
docker compose ps          # 查看状态与健康检查
docker compose logs -f web # 查看应用日志
docker compose down        # 停止并删除容器（数据卷保留）
docker compose down -v     # 同时删除数据卷（清空数据库）
```

## 四、IaaS 部署（阿里云 ECS / Ubuntu）

见 `deploy/iaas_ubuntu.sh`。将源码上传至 `/opt/taskmanager` 后以 root 执行：

```bash
scp -r ./* root@<ECS公网IP>:/opt/taskmanager/
ssh root@<ECS公网IP> "bash /opt/taskmanager/deploy/iaas_ubuntu.sh"
```

脚本自动完成 Python 虚拟环境、Gunicorn systemd 服务、Nginx 反向代理配置，并设置开机自启。云安全组需放行 80 端口。

## 五、PaaS 部署

### Render（推荐用于复现实验）

1. 将源码推送到 GitHub 仓库；
2. Render 控制台选择 **New + → Blueprint**，识别 `render.yaml`；
3. 应用自动构建并通过 `https://<服务名>.onrender.com` 访问。

也可手动创建 Web Service：Build Command 填 `pip install -r requirements.txt`，Start Command 填 `gunicorn app:app --bind 0.0.0.0:$PORT`，健康检查路径填 `/health`。

### 阿里云 SAE / 其他容器 PaaS

先用 `docker build` 构建镜像并推送至镜像仓库（ACR），在 SAE 创建应用时选择该镜像，配置端口 8000、环境变量 `DB_PATH=/data/taskmanager.db` 与持久存储（或外接 RDS），平台自动完成实例调度、负载均衡与弹性伸缩。

## 六、目录结构

```
.
├── app.py                # Flask 应用（路由、数据库初始化、鉴权）
├── requirements.txt
├── templates/            # Jinja2 页面
├── static/style.css
├── Dockerfile            # 应用镜像构建
├── docker-compose.yml    # web + nginx 编排
├── nginx.conf
├── render.yaml           # Render PaaS 蓝图
├── Procfile
└── deploy/iaas_ubuntu.sh # ECS 一键部署脚本
```

## 七、说明与局限

- SQLite 为单文件数据库，适合教学与小规模演示；多实例水平扩展时应切换为 MySQL/PostgreSQL。
- PaaS 免费实例的本地磁盘在重新部署后可能重置，生产环境应挂载持久卷或使用托管数据库。
- `ALLOW_DEMO=1` 时开放 `/demo` 免登录入口，仅用于演示截图，生产环境请勿设置该变量。
