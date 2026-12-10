import json
import sqlite3
import tempfile
import unittest
import httpx
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver
from agent import ask, build_graph
from backend import create_app
from gateway import Gateway
from tools import ToolCatalog

ALICE, BOB = "alice-test-token-123456", "bob-test-token-12345678"
TOKENS = {ALICE: "alice", BOB: "bob"}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "shop.db"
        self.now = datetime(2030, 1, 10, tzinfo=timezone.utc)
        self.app = create_app(self.path, TOKENS, lambda: self.now)
        self.store, self.client = self.app.state.store, TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def call(self, method, path, user="alice", **kwargs):
        headers = {"Authorization": "Bearer " + (ALICE if user == "alice" else BOB)}
        headers.update(kwargs.pop("headers", {}))
        return self.client.request(method, path, headers=headers, **kwargs)

    def draft(self, **changes):
        body = {"kind": "return", "order_id": "A100", "reason": "defect",
                "summary": "左耳无声，重新配对后仍无效"}
        body.update(changes)
        response = self.call("POST", "/drafts", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["id"]

    def confirm(self, draft, **kwargs):
        return self.call("POST", f"/drafts/{draft}/confirm",
                         headers={"Idempotency-Key": draft}, **kwargs)

    def count(self, table):
        # 表名来自测试代码固定值，不接受用户输入。
        with self.store.connection() as conn:
            return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


class ApiTests(Fixture):
    def test_auth(self):
        self.assertEqual(self.client.get("/orders").status_code, 401)
        self.assertEqual(self.client.get("/orders", headers={
            "Authorization": "Bearer wrong"}).status_code, 401)
        self.assertEqual(self.call("GET", "/me").json()["user_id"], "alice")

    def test_order_scope(self):
        rows = self.call("GET", "/orders").json()
        self.assertEqual({r["id"] for r in rows}, {"A100", "A101", "A102"})
        for path in ["/orders/B100", "/orders/B100/logistics",
                     "/orders/B100/eligibility"]:
            self.assertEqual(self.call("GET", path).status_code, 404)

    def test_products(self):
        rows = self.call("GET", "/products", params={"q": "耳机"}).json()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["stock"], 0)

    def test_logistics(self):
        self.assertEqual(self.call("GET", "/orders/A100/logistics").json()
                         ["last_event"], "已签收")

    def test_eligibility(self):
        for order, expected in [("A100", True), ("A101", False), ("A102", False)]:
            self.assertEqual(self.call("GET", f"/orders/{order}/eligibility")
                             .json()["eligible"], expected)

    def test_prepared_is_not_submitted(self):
        draft = self.draft()
        self.assertEqual(self.count("requests"), 0)
        row = self.call("GET", f"/drafts/{draft}").json()
        self.assertEqual(row["status"], "prepared")
        self.assertEqual(row["snapshot"]["amount_cents"], 17900)

    def test_forged_input(self):
        for extra in [{"owner": "bob"}, {"amount_cents": 1}, {"confirmed": True}]:
            body = {"kind": "return", "order_id": "A100", "reason": "defect",
                    "summary": "故障", **extra}
            self.assertEqual(self.call("POST", "/drafts", json=body).status_code, 422)
        self.assertEqual(self.count("drafts"), 0)

    def test_ineligible_prepare(self):
        for order, status in [("A101", 409), ("A102", 409), ("B100", 404)]:
            body = {"kind": "return", "order_id": order, "reason": "defect",
                    "summary": "故障"}
            self.assertEqual(self.call("POST", "/drafts", json=body).status_code, status)

    def test_submit(self):
        draft = self.draft()
        result = self.confirm(draft)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["status"], "submitted")
        self.assertEqual((self.count("requests"), self.count("audit")), (1, 1))

    def test_replay(self):
        draft = self.draft()
        first, second = self.confirm(draft).json(), self.confirm(draft).json()
        self.assertEqual(first["id"], second["id"])
        self.assertTrue(second["replayed"])
        self.assertEqual(self.count("requests"), 1)

    def test_concurrent_same_draft(self):
        draft = self.draft()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.confirm(draft), range(2)))
        self.assertEqual([r.status_code for r in results], [200, 200])
        self.assertEqual(results[0].json()["id"], results[1].json()["id"])
        self.assertEqual((self.count("requests"), self.count("audit")), (1, 1))

    def test_two_drafts_one_order(self):
        drafts = [self.draft(), self.draft()]
        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(r.status_code for r in pool.map(self.confirm, drafts))
        self.assertEqual(codes, [200, 409])
        self.assertEqual(self.count("requests"), 1)

    def test_expired_draft(self):
        draft = self.draft()
        self.now += timedelta(minutes=16)
        self.assertEqual(self.confirm(draft).status_code, 409)
        self.assertEqual(self.count("requests"), 0)

    def test_order_changed(self):
        draft = self.draft()
        with self.store.connection(True) as conn:
            conn.execute("UPDATE orders SET version=2,paid_cents=100 WHERE id='A100'")
        self.assertEqual(self.confirm(draft).status_code, 409)
        self.assertEqual(self.count("requests"), 0)

    def test_policy_changed(self):
        draft = self.draft()
        self.store.policy_version = "DEMO_RETURN_V2"
        self.assertEqual(self.confirm(draft).status_code, 409)

    def test_wrong_key(self):
        draft = self.draft()
        self.assertEqual(self.call("POST", f"/drafts/{draft}/confirm",
                                   headers={"Idempotency-Key": "other"}).status_code, 409)
        self.assertEqual(self.call("POST", f"/drafts/{draft}/confirm").status_code, 422)

    def test_draft_and_request_scope(self):
        draft = self.draft()
        self.assertEqual(self.confirm(draft, user="bob").status_code, 404)
        self.assertEqual(self.call("GET", f"/drafts/{draft}", user="bob").status_code, 404)
        request = self.confirm(draft).json()["id"]
        self.assertEqual(self.call("GET", f"/requests/{request}", user="bob").status_code, 404)
        self.assertEqual(self.call("GET", "/requests", user="bob").json(), [])

    def test_restart_replay(self):
        draft = self.draft()
        first = self.confirm(draft).json()["id"]
        with TestClient(create_app(self.path, TOKENS, lambda: self.now)) as restarted:
            result = restarted.post(f"/drafts/{draft}/confirm", headers={
                "Authorization": "Bearer " + ALICE, "Idempotency-Key": draft})
        self.assertEqual(result.json()["id"], first)

    def test_replay_after_expiry(self):
        draft = self.draft()
        first = self.confirm(draft).json()["id"]
        self.now += timedelta(days=2)
        self.assertEqual(self.confirm(draft).json()["id"], first)

    def test_lost_response(self):
        draft = self.draft()
        self.client.headers["Authorization"] = "Bearer " + ALICE
        client = self.client

        class LostReply:
            lost = False

            def request(self, method, path, **kwargs):
                response = client.request(method, path, **kwargs)
                if method == "POST" and path.endswith("/confirm") and not self.lost:
                    self.lost = True
                    raise httpx.ReadTimeout("模拟服务端提交后响应丢失")
                return response

        gateway = Gateway(LostReply())
        with self.assertRaises(httpx.ReadTimeout):
            gateway.confirm(draft)
        receipt = gateway.confirm(draft)
        self.assertTrue(receipt["replayed"])
        self.assertEqual(self.count("requests"), 1)

    def test_handoff(self):
        draft = self.draft(kind="handoff", order_id="", reason="", summary="需要人工排查")
        self.assertEqual(self.count("requests"), 0)
        request = self.confirm(draft).json()
        self.assertEqual((request["kind"], request["status"]), ("handoff", "submitted"))

    def test_transaction_rollback(self):
        draft = self.draft()
        with self.store.connection() as conn:
            conn.execute("""CREATE TRIGGER stop_audit BEFORE INSERT ON audit
BEGIN SELECT RAISE(ABORT,'injected failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.confirm("alice", draft, draft)
        self.assertEqual(self.count("requests"), 0)
        self.assertEqual(self.store.draft("alice", draft)["status"], "prepared")

    def test_sql_input_and_draft_list(self):
        result = self.call("GET", "/products", params={"q": "'; DROP TABLE orders; --"})
        self.assertEqual(result.json(), [])
        self.draft()
        self.assertEqual(len(self.call("GET", "/drafts").json()), 1)
        self.assertEqual(self.call("GET", "/drafts", user="bob").json(), [])


class FakeIndex:
    hits = [{"ref": "1234567890abcdef", "text": "请先重新配对。", "source": "product.md"}]

    def search(self, query):
        return self.hits


class FakeModel:
    def __init__(self, replies):
        self.replies, self.requests = iter(replies), []

    def complete(self, messages, tools):
        self.requests.append(messages)
        return next(self.replies)


def call_message(name, args):
    return {"role": "assistant", "tool_calls": [{"id": "call_1", "type": "function",
                                                 "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}]}


class AgentTests(Fixture):
    def setUp(self):
        super().setUp()
        self.client.headers["Authorization"] = "Bearer " + ALICE
        self.index = FakeIndex()
        self.catalog = ToolCatalog(Gateway(self.client), self.index)

    def run_agent(self, replies, text="请处理我的问题"):
        model = FakeModel(replies)
        with SqliteSaver.from_conn_string(":memory:") as saver:
            graph = build_graph(model, self.catalog, saver)
            return ask(graph, self.catalog, "demo", text), model

    def test_no_confirmation_tool(self):
        self.assertNotIn("confirm", self.catalog.definitions)
        result = self.catalog.run("confirm", '{"draft_id":"x"}')
        self.assertFalse(result["ok"])
        self.assertEqual(self.count("requests"), 0)

    def test_prepare_stops_before_submit(self):
        message = call_message("prepare_return", {"order_id": "A100",
                                                  "reason": "defect", "summary": "左耳无声"})
        result, model = self.run_agent([message])
        self.assertIn("尚未提交", result["answer"])
        self.assertEqual(len(model.requests), 1)
        self.assertEqual((len(result["draft_ids"]), self.count("requests")), (1, 0))

    def test_order_receipt_and_token(self):
        result, model = self.run_agent([call_message("get_order", {"order_id": "A100"}),
                                        {"role": "assistant", "content": "已签收"}])
        self.assertEqual(model.requests[1][-1]["tool_call_id"], "call_1")
        self.assertEqual(result["receipts"][0]["result"]["data"]["paid_cents"], 17900)
        self.assertNotIn(ALICE, json.dumps(result))

    def test_forged_tool_fields(self):
        for args in [{"order_id": "B100", "owner": "bob"}, {"order_id": "../orders"}]:
            self.assertFalse(self.catalog.run("get_order", json.dumps(args))["ok"])

    def test_cross_user_tool(self):
        result = self.catalog.run("get_order", '{"order_id":"B100"}')
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], 404)

    def test_citations(self):
        for answer, expected in [("说明[1234567890abcdef]", "说明"),
                                 ("说明[ffffffffffffffff]", "未通过")]:
            result, _ = self.run_agent([call_message("search_knowledge", {"query": "故障"}),
                                        {"role": "assistant", "content": answer}])
            self.assertIn(expected, result["answer"])

    def test_no_evidence(self):
        self.index.hits = []
        result, _ = self.run_agent([call_message("search_knowledge", {"query": "故障"}),
                                    {"role": "assistant", "content": "没有依据的答案"}])
        self.assertIn("未获得足够", result["answer"])

    def test_step_limit(self):
        result, model = self.run_agent([call_message("list_orders", {})] * 4)
        self.assertIn("调用上限", result["answer"])
        self.assertEqual(len(model.requests), 4)

    def test_tool_budget(self):
        message = call_message("list_orders", {})
        call = message["tool_calls"][0]
        message["tool_calls"] = [{**call, "id": f"call_{i}"} for i in range(9)]
        result, _ = self.run_agent([message, {"role": "assistant", "content": "查询结束"}])
        self.assertEqual(len(result["receipts"]), 9)
        self.assertFalse(result["receipts"][-1]["result"]["ok"])

    def test_user_thread_isolation(self):
        with SqliteSaver.from_conn_string(":memory:") as saver:
            alice = build_graph(FakeModel([{"role": "assistant", "content": "Alice会话"}]),
                                self.catalog, saver)
            ask(alice, self.catalog, "demo", "你好")
            with TestClient(self.app, headers={"Authorization": "Bearer " + BOB}) as client:
                catalog = ToolCatalog(Gateway(client), self.index)
                bob = build_graph(FakeModel([{"role": "assistant", "content": "Bob会话"}]),
                                  catalog, saver)
                result = ask(bob, catalog, "demo", "你好")
        self.assertNotIn("Alice会话", json.dumps(result, ensure_ascii=False))

    def test_model_failure(self):
        result, _ = self.run_agent([])
        self.assertIn("模型请求失败", result["answer"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
