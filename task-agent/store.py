"""存储层：只负责 SQLite 读写，不掺任何模型或交互逻辑。"""
import sqlite3
from contextlib import closing
from pathlib import Path


class TaskStore:
    def __init__(self, path):
        # Path 对象负责自动建立父目录（如 data/），避免首次运行时报目录不存在
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # IF NOT EXISTS 允许程序反复启动；with conn 成功提交、异常回滚
        with closing(self.connect()) as conn, conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    due_date TEXT NOT NULL DEFAULT '',
                    priority TEXT NOT NULL DEFAULT 'normal',
                    status TEXT NOT NULL DEFAULT 'pending'
                )
            """)

    def connect(self):
        # row_factory 让查询结果能直接转成带字段名的 dict
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn

    def add_task(self, title, due_date="", priority="normal"):
        # 插入后立即读回真实记录，把数据库生成的 id 交给上层
        with closing(self.connect()) as conn, conn:
            cursor = conn.execute(
                "INSERT INTO tasks (title, due_date, priority) "
                "VALUES (?, ?, ?)", (title, due_date, priority)
            )
            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?",
                (cursor.lastrowid,)
            ).fetchone()
            return dict(row)

    def list_tasks(self, status="all", priority="all",
                   due_from="", due_to=""):
        # 条件逐条拼接，值一律走参数绑定，杜绝 SQL 注入
        clauses, values = [], []
        for column, value in (("status", status),
                              ("priority", priority)):
            if value != "all":
                clauses.append(f"{column} = ?")
                values.append(value)
        # 没有截止日期的任务（空字符串）不参与日期范围筛选
        if due_from:
            clauses.append("due_date != '' AND due_date >= ?")
            values.append(due_from)
        if due_to:
            clauses.append("due_date != '' AND due_date <= ?")
            values.append(due_to)
        query = "SELECT * FROM tasks"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        with closing(self.connect()) as conn:
            rows = conn.execute(
                query + " ORDER BY id", values
            ).fetchall()
            return [dict(row) for row in rows]

    def update_task(self, task_id, **changes):
        # 列名只能来自固定白名单，所有值均参数化。
        allowed = {"title", "due_date", "priority", "status"}
        if not changes or not set(changes) <= allowed:
            raise ValueError("修改字段不合法")
        assignments = ", ".join(f"{key} = ?" for key in changes)
        values = [*changes.values(), task_id]
        with closing(self.connect()) as conn, conn:
            cursor = conn.execute(
                f"UPDATE tasks SET {assignments} WHERE id = ?",
                values
            )
            if cursor.rowcount == 0:
                raise ValueError("任务不存在")
            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            return dict(row)

    def complete_task(self, task_id):
        # 复用 update_task：重复完成不会报错，仍然成功返回 done 状态
        return self.update_task(task_id, status="done")
