#!/usr/bin/env bash
# =============================================================
# IaaS 部署脚本：阿里云 ECS / 任意 Ubuntu 22.04 云主机
# 架构：Nginx(80) -> Gunicorn(127.0.0.1:8000) -> Flask -> SQLite
# 用法（root）：
#   1. 先把源码上传到 /opt/taskmanager
#      本地执行：scp -r 源码/* root@<ECS公网IP>:/opt/taskmanager/
#   2. 在服务器执行：bash /opt/taskmanager/deploy/iaas_ubuntu.sh
# =============================================================
set -euo pipefail

APP_DIR="/opt/taskmanager"
DATA_DIR="/data/taskmanager"
APP_USER="www-data"

echo "[1/6] 安装系统依赖..."
apt-get update -y
DEBIAN_FRONTEND=noninteractive apt-get install -y python3-venv python3-pip nginx

echo "[2/6] 创建数据目录..."
mkdir -p "${DATA_DIR}"
chown -R "${APP_USER}:${APP_USER}" "${DATA_DIR}"

echo "[3/6] 创建 Python 虚拟环境并安装依赖..."
cd "${APP_DIR}"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv/bin/pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

echo "[4/6] 注册 systemd 服务..."
SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
cat > /etc/systemd/system/taskmanager.service <<EOF
[Unit]
Description=Student Task Manager (Gunicorn)
After=network.target

[Service]
User=${APP_USER}
Group=${APP_USER}
WorkingDirectory=${APP_DIR}
Environment="DB_PATH=${DATA_DIR}/taskmanager.db"
Environment="SECRET_KEY=${SECRET}"
ExecStart=${APP_DIR}/.venv/bin/gunicorn -w 2 -b 127.0.0.1:8000 app:app
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now taskmanager
systemctl restart taskmanager

echo "[5/6] 配置 Nginx 反向代理..."
cat > /etc/nginx/sites-available/taskmanager <<'EOF'
server {
    listen 80;
    server_name _;
    client_max_body_size 10m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
EOF
ln -sf /etc/nginx/sites-available/taskmanager /etc/nginx/sites-enabled/taskmanager
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl restart nginx

echo "[6/6] 完成。本机健康检查："
sleep 2
curl -s http://127.0.0.1:8000/health || true
echo
echo "请在云控制台安全组放行 80 端口，浏览器访问 http://<ECS公网IP>/"
