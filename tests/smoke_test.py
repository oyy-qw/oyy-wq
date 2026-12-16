# -*- coding: utf-8 -*-
"""无需浏览器的冒烟测试：使用 Flask 测试客户端验证核心功能。
运行：python tests/smoke_test.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["DB_PATH"] = os.path.join(tempfile.gettempdir(), "taskmanager_smoke.db")
os.environ["ALLOW_DEMO"] = "1"
if os.path.exists(os.environ["DB_PATH"]):
    os.remove(os.environ["DB_PATH"])

import app as application  # noqa: E402

application.init_db()
client = application.app.test_client()
passed = []


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    passed.append(name)
    print(f"[PASS] {name}")


# 1. 健康检查
resp = client.get("/health")
check("健康检查 /health 返回 200 且 status=ok",
      resp.status_code == 200 and resp.get_json()["status"] == "ok")

# 2. 未登录访问首页应重定向到登录
resp = client.get("/", follow_redirects=False)
check("未登录访问 / 重定向到登录页", resp.status_code == 302 and "/login" in resp.headers["Location"])

# 3. 错误密码登录失败
resp = client.post("/login", data={"username": "demo", "password": "wrong"})
check("错误密码无法登录", resp.status_code == 200 and "用户名或密码错误" in resp.text)

# 4. 正确登录
resp = client.post("/login", data={"username": "demo", "password": "demo123456"},
                   follow_redirects=True)
check("demo 账号登录成功并看到任务列表", resp.status_code == 200 and "我的任务" in resp.text)

# 5. 新建任务
resp = client.post("/tasks/new", data={
    "title": "冒烟测试新增任务",
    "description": "由自动化测试创建",
    "status": "todo",
    "due_date": "2026-12-30",
}, follow_redirects=True)
check("新建任务后列表包含该任务", "冒烟测试新增任务" in resp.text)

# 取新任务 id
import sqlite3  # noqa: E402
conn = sqlite3.connect(os.environ["DB_PATH"])
task_id = conn.execute(
    "SELECT id FROM tasks WHERE title=?", ("冒烟测试新增任务",)
).fetchone()[0]
conn.close()

# 6. 状态流转 todo -> doing
client.post(f"/tasks/{task_id}/status", data={"redirect_status": ""})
conn = sqlite3.connect(os.environ["DB_PATH"])
status = conn.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
conn.close()
check("点击开始处理后状态变为 doing", status == "doing")

# 7. 编辑任务
resp = client.post(f"/tasks/{task_id}/edit", data={
    "title": "冒烟测试任务-已编辑",
    "description": "修改后的描述",
    "status": "doing",
    "due_date": "2026-12-31",
}, follow_redirects=True)
check("编辑后标题更新", "冒烟测试任务-已编辑" in resp.text)

# 8. 删除任务
resp = client.post(f"/tasks/{task_id}/delete", follow_redirects=True)
check("删除后列表不再包含该任务", "冒烟测试任务-已编辑" not in resp.text)

# 9. 注册新用户并自动登录
resp = client.post("/register", data={"username": "newuser01", "password": "abc123"},
                   follow_redirects=True)
check("注册成功并自动进入列表", resp.status_code == 200 and "我的任务" in resp.text)

print(f"\n全部 {len(passed)} 项冒烟测试通过。")
