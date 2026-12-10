import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path


class DomainError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY, name TEXT, price_cents INTEGER, stock INTEGER, spec TEXT);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY, owner TEXT, product_id TEXT, status TEXT,
    delivered_on TEXT, paid_cents INTEGER, version INTEGER);
CREATE TABLE IF NOT EXISTS drafts (
    id TEXT PRIMARY KEY, owner TEXT, kind TEXT, snapshot TEXT,
    expires_at INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY, owner TEXT, draft_id TEXT UNIQUE,
    order_id TEXT, kind TEXT, status TEXT, snapshot TEXT, created_at TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_return_per_order
    ON requests(order_id) WHERE kind='return';
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY, owner TEXT, event TEXT, entity_id TEXT, at TEXT);
"""


class Store:
    policy_version = "DEMO_RETURN_V1"

    def __init__(self, path, clock=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        with self.connection() as conn:
            conn.executescript(SCHEMA)
        self.seed_demo()

    @contextmanager
    def connection(self, write=False):
        conn = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            if write:
                conn.commit()
        except Exception:
            if write:
                conn.rollback()
            raise
        finally:
            conn.close()

    def seed_demo(self):
        today = self.clock().astimezone(timezone(timedelta(hours=8))).date()
        recent = (today - timedelta(days=2)).isoformat()
        old = (today - timedelta(days=12)).isoformat()
        with self.connection(True) as conn:
            conn.executemany("INSERT OR IGNORE INTO products VALUES (?,?,?,?,?)", [
                ("E100", "星桥入门耳机", 19900, 12, "蓝牙连接 支持双耳重置"),
                ("E200", "星桥降噪耳机", 29900, 0, "支持主动降噪"),
                ("L100", "星桥桌面灯", 8900, 20, "三档亮度 USB供电")])
            conn.executemany("INSERT OR IGNORE INTO orders VALUES (?,?,?,?,?,?,?)", [
                ("A100", "alice", "E100", "delivered", recent, 17900, 1),
                ("A101", "alice", "L100", "shipped", "", 8900, 1),
                ("A102", "alice", "E100", "delivered", old, 19900, 1),
                ("B100", "bob", "E200", "delivered", recent, 27900, 1)])

    def products(self, query):
        with self.connection() as conn:
            rows = conn.execute("SELECT * FROM products WHERE name LIKE ? LIMIT 10",
                                ("%" + query + "%",)).fetchall()
        return [dict(row) for row in rows]

    def orders(self, user):
        with self.connection() as conn:
            rows = conn.execute("SELECT id,status,product_id FROM orders WHERE owner=?",
                                (user,)).fetchall()
        return [dict(row) for row in rows]

    def read_order(self, conn, user, order_id):
        row = conn.execute("""SELECT o.id,o.product_id,o.status,o.delivered_on,
o.paid_cents,o.version,p.name FROM orders o JOIN products p
ON p.id=o.product_id WHERE o.id=? AND o.owner=?""",
                           (order_id, user)).fetchone()
        if row is None:
            raise DomainError(404, "订单不存在或不可访问")
        return dict(row)

    def order(self, user, order_id):
        with self.connection() as conn:
            return self.read_order(conn, user, order_id)

    def logistics(self, user, order_id):
        order = self.order(user, order_id)
        return {"order_id": order_id, "status": order["status"],
                "last_event": "已签收" if order["status"] == "delivered" else "运输中",
                "delivered_on": order["delivered_on"], "source": "模拟物流服务"}

    def eligibility(self, conn, user, order_id):
        order = self.read_order(conn, user, order_id)
        reason = "符合本教程模拟规则"
        if order["status"] != "delivered":
            reason = "仅已签收订单可申请，其他情况请转人工"
        else:
            today = self.clock().astimezone(timezone(timedelta(hours=8))).date()
            days = (today - datetime.fromisoformat(
                order["delivered_on"]).date()).days
            if not 0 <= days <= 7:
                reason = "不在本教程模拟的签收后7日范围内"
        exists = conn.execute("SELECT id FROM requests WHERE order_id=? AND kind='return'",
                             (order_id,)).fetchone()
        if exists:
            reason = "该订单已有售后申请，请查询原申请"
        return {"eligible": reason == "符合本教程模拟规则", "reason": reason,
                "policy_version": self.policy_version}

    def check(self, user, order_id):
        with self.connection() as conn:
            return self.eligibility(conn, user, order_id)

    def prepare(self, user, data):
        with self.connection(True) as conn:
            snapshot = {**data, "policy_version": self.policy_version}
            if data["kind"] == "return":
                if not data["order_id"] or data["reason"] not in {"defect", "unwanted"}:
                    raise DomainError(422, "退货草稿缺少订单或合法原因")
                result = self.eligibility(conn, user, data["order_id"])
                if not result["eligible"]:
                    raise DomainError(409, result["reason"])
                order = self.read_order(conn, user, data["order_id"])
                snapshot.update(product=order["name"], amount_cents=order["paid_cents"],
                                currency="CNY",
                                order_version=order["version"])
            elif data["order_id"]:
                self.read_order(conn, user, data["order_id"])
            draft_id = uuid.uuid4().hex
            expires = int((self.clock() + timedelta(minutes=15)).timestamp())
            conn.execute("INSERT INTO drafts VALUES (?,?,?,?,?,?)",
                         (draft_id, user, data["kind"], json.dumps(snapshot,
                                                                   ensure_ascii=False), expires, "prepared"))
        return {"id": draft_id, "snapshot": snapshot, "expires_at": expires,
                "status": "prepared", "request_id": None}

    def draft(self, user, draft_id):
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM drafts WHERE id=? AND owner=?",
                               (draft_id, user)).fetchone()
            if row is None:
                raise DomainError(404, "草稿不存在或不可访问")
            request = conn.execute("SELECT id FROM requests WHERE draft_id=? AND owner=?",
                                   (draft_id, user)).fetchone()
        return {"id": row["id"], "snapshot": json.loads(row["snapshot"]),
                "expires_at": row["expires_at"], "status": row["status"],
                "request_id": request["id"] if request else None}

    def drafts(self, user):
        with self.connection() as conn:
            rows = conn.execute("""SELECT id,kind,status,expires_at FROM drafts
WHERE owner=? ORDER BY expires_at DESC LIMIT 20""", (user,)).fetchall()
        return [dict(row) for row in rows]

    def confirm(self, user, draft_id, key):
        if key != draft_id:
            raise DomainError(409, "幂等键必须与当前草稿ID一致")
        with self.connection(True) as conn:
            draft = conn.execute("SELECT * FROM drafts WHERE id=? AND owner=?",
                                 (draft_id, user)).fetchone()
            if draft is None:
                raise DomainError(404, "草稿不存在或不可访问")
            previous = conn.execute("SELECT * FROM requests WHERE draft_id=? AND owner=?",
                                    (draft_id, user)).fetchone()
            if previous:
                return {"id": previous["id"], "kind": previous["kind"],
                        "status": previous["status"], "replayed": True}
            if draft["expires_at"] <= int(self.clock().timestamp()):
                raise DomainError(409, "草稿已过期，请重新生成后确认")
            snapshot = json.loads(draft["snapshot"])
            if draft["kind"] == "return":
                order = self.read_order(conn, user, snapshot["order_id"])
                result = self.eligibility(conn, user, snapshot["order_id"])
                if (not result["eligible"] or order["version"] != snapshot["order_version"]
                        or snapshot["policy_version"] != self.policy_version
                        or snapshot["amount_cents"] != order["paid_cents"]):
                    raise DomainError(409, "订单或规则已变化，请重新核对并生成草稿")
            request_id = uuid.uuid4().hex
            conn.execute("INSERT INTO requests VALUES (?,?,?,?,?,?,?,?)",
                         (request_id, user, draft_id, snapshot["order_id"],
                          draft["kind"], "submitted", draft["snapshot"],
                          self.clock().isoformat()))
            conn.execute("UPDATE drafts SET status='confirmed' WHERE id=?", (draft_id,))
            conn.execute("INSERT INTO audit(owner,event,entity_id,at) VALUES (?,?,?,?)",
                         (user, "request_submitted", request_id, self.clock().isoformat()))
        return {"id": request_id, "kind": draft["kind"],
                "status": "submitted", "replayed": False}

    def request(self, user, request_id):
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM requests WHERE id=? AND owner=?",
                               (request_id, user)).fetchone()
            if row is None:
                raise DomainError(404, "申请不存在或不可访问")
        return {"id": row["id"], "kind": row["kind"], "status": row["status"],
                "snapshot": json.loads(row["snapshot"]), "created_at": row["created_at"]}

    def requests(self, user):
        with self.connection() as conn:
            rows = conn.execute("SELECT id,kind,status FROM requests WHERE owner=?",
                                (user,)).fetchall()
        return [dict(row) for row in rows]
