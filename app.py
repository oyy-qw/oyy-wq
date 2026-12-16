# -*- coding: utf-8 -*-
"""学生任务管理系统：Flask + SQLite 单文件应用。

功能：用户注册/登录/退出、任务增删改查、状态流转、按状态筛选、健康检查。
数据库路径可通过环境变量 DB_PATH 指定（容器内挂载到 /data 数据卷）。
"""
import os
import sqlite3
from datetime import datetime

from flask import (
    Flask, g, render_template, request, redirect, url_for, session, flash, jsonify
)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "data", "taskmanager.db"))
ALLOW_DEMO = os.environ.get("ALLOW_DEMO", "0") == "1"

STATUS_LABELS = {"todo": "待办", "doing": "进行中", "done": "已完成"}
STATUS_FLOW = {"todo": "doing", "doing": "done", "done": "todo"}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-secret-key")


def get_db():
    if "db" not in g:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """首次启动时建表并写入演示账号，重复执行不会产生脏数据。"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'todo',
            due_date TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """
    )
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT OR IGNORE INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
        ("demo", generate_password_hash("demo123456"), now),
    )
    cur = conn.execute("SELECT id FROM users WHERE username = ?", ("demo",))
    demo_id = cur.fetchone()[0]
    count = conn.execute("SELECT COUNT(*) FROM tasks WHERE user_id = ?", (demo_id,)).fetchone()[0]
    if count == 0:
        samples = [
            ("完成云计算 Docker 实验报告", "整理 Dockerfile 与 docker-compose 部署过程截图", "doing", "2026-12-25"),
            ("复习计算机网络错题", "三重 DES、数字签名、KDC 等易错点", "todo", "2026-12-20"),
            ("提交 IaaS/PaaS 对比报告", "附 Web 应用源码与部署步骤", "done", "2026-12-18"),
        ]
        for title, desc, status, due in samples:
            conn.execute(
                """INSERT INTO tasks
                   (user_id, title, description, status, due_date, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (demo_id, title, desc, status, due, now, now),
            )
    conn.commit()
    conn.close()


def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    return get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()


def login_required(fn):
    from functools import wraps

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("user_id") is None:
            flash("请先登录", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)

    return wrapper


@app.context_processor
def inject_globals():
    return {"current_user": current_user(), "STATUS_LABELS": STATUS_LABELS}


@app.route("/health")
def health():
    """容器健康检查与负载均衡探活接口。"""
    try:
        get_db().execute("SELECT 1")
        return jsonify(status="ok", time=datetime.now().isoformat(timespec="seconds"))
    except Exception as exc:  # noqa: BLE001
        return jsonify(status="error", detail=str(exc)), 500


@app.route("/")
@login_required
def index():
    status = request.args.get("status", "")
    uid = session["user_id"]
    sql = "SELECT * FROM tasks WHERE user_id = ?"
    params = [uid]
    if status in STATUS_LABELS:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY CASE status WHEN 'doing' THEN 0 WHEN 'todo' THEN 1 ELSE 2 END, due_date, id DESC"
    tasks = get_db().execute(sql, params).fetchall()
    stats = {
        s: get_db().execute(
            "SELECT COUNT(*) FROM tasks WHERE user_id = ? AND status = ?", (uid, s)
        ).fetchone()[0]
        for s in STATUS_LABELS
    }
    return render_template("index.html", tasks=tasks, stats=stats, active=status)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if len(username) < 3 or len(password) < 6:
            flash("用户名至少 3 个字符，密码至少 6 位", "danger")
            return render_template("register.html")
        db = get_db()
        exists = db.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
        if exists:
            flash("用户名已存在", "danger")
            return render_template("register.html")
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur = db.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, generate_password_hash(password), now),
        )
        db.commit()
        session.clear()
        session["user_id"] = cur.lastrowid
        flash("注册成功，已自动登录", "success")
        return redirect(url_for("index"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("用户名或密码错误", "danger")
            return render_template("login.html")
        session.clear()
        session["user_id"] = user["id"]
        flash("登录成功", "success")
        return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("已退出登录", "info")
    return redirect(url_for("login"))


@app.route("/tasks/new", methods=["GET", "POST"])
@login_required
def task_new():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("任务标题不能为空", "danger")
            return render_template("form.html", task=None)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        get_db().execute(
            """INSERT INTO tasks
               (user_id, title, description, status, due_date, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                session["user_id"],
                title,
                request.form.get("description", "").strip(),
                request.form.get("status", "todo"),
                request.form.get("due_date", ""),
                now,
                now,
            ),
        )
        get_db().commit()
        flash("任务已创建", "success")
        return redirect(url_for("index"))
    return render_template("form.html", task=None)


@app.route("/tasks/<int:task_id>/edit", methods=["GET", "POST"])
@login_required
def task_edit(task_id):
    db = get_db()
    task = db.execute(
        "SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, session["user_id"])
    ).fetchone()
    if task is None:
        flash("任务不存在或无权操作", "danger")
        return redirect(url_for("index"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("任务标题不能为空", "danger")
            return render_template("form.html", task=task)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """UPDATE tasks SET title=?, description=?, status=?, due_date=?, updated_at=?
               WHERE id=? AND user_id=?""",
            (
                title,
                request.form.get("description", "").strip(),
                request.form.get("status", "todo"),
                request.form.get("due_date", ""),
                now,
                task_id,
                session["user_id"],
            ),
        )
        db.commit()
        flash("任务已更新", "success")
        return redirect(url_for("index"))
    return render_template("form.html", task=task)


@app.route("/tasks/<int:task_id>/status", methods=["POST"])
@login_required
def task_status(task_id):
    db = get_db()
    task = db.execute(
        "SELECT status FROM tasks WHERE id = ? AND user_id = ?",
        (task_id, session["user_id"]),
    ).fetchone()
    if task:
        new_status = STATUS_FLOW.get(task["status"], "todo")
        db.execute(
            "UPDATE tasks SET status=?, updated_at=? WHERE id=?",
            (new_status, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), task_id),
        )
        db.commit()
    return redirect(url_for("index", status=request.form.get("redirect_status", "")))


@app.route("/tasks/<int:task_id>/delete", methods=["POST"])
@login_required
def task_delete(task_id):
    db = get_db()
    db.execute(
        "DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, session["user_id"])
    )
    db.commit()
    flash("任务已删除", "info")
    return redirect(url_for("index"))


@app.route("/demo")
def demo_login():
    """仅在 ALLOW_DEMO=1 时启用，用于无交互环境下的自动截图与演示。"""
    if not ALLOW_DEMO:
        return redirect(url_for("login"))
    user = get_db().execute("SELECT id FROM users WHERE username='demo'").fetchone()
    session.clear()
    session["user_id"] = user["id"]
    return redirect(url_for("index"))


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), debug=False)
