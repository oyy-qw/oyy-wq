# 学生任务管理系统容器镜像
# 基础镜像固定大版本，避免 latest 带来的不可复现问题
FROM python:3.12-slim

LABEL maintainer="0263217521 欧阳燚"
LABEL app="student-task-manager"
LABEL version="1.0"

# 环境变量：Python 不生成 pyc、日志直接输出、关闭缓冲
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DB_PATH=/data/taskmanager.db

WORKDIR /app

# 先单独复制依赖清单，利用 Docker 分层缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    -i https://pypi.tuna.tsinghua.edu.cn/simple

# 复制业务代码
COPY . .

# 数据目录（SQLite 文件），运行时由命名卷挂载持久化
RUN mkdir -p /data
VOLUME ["/data"]

EXPOSE 8000

# 容器级健康检查，compose / 编排平台可据此判断存活
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

# 生产用 gunicorn 启动两个工作进程
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:8000", "--access-logfile", "-", "app:app"]
