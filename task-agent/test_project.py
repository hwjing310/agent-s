"""离线测试：不依赖 API Key 和网络，覆盖存储层、工具层与 Agent 循环。"""
import json
import tempfile
import unittest
from pathlib import Path

from agent import TaskAgent
from store import TaskStore
from tools import TOOLS, execute_tool, validate_args


class ScriptedModel:
    """按预设脚本依次返回模型回复，用来离线复现 Agent 循环。"""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, messages, tools):
        self.calls.append((list(messages), tools))
        if not self.responses:
            raise AssertionError("模型脚本已用尽")
        return self.responses.pop(0)


def tool_call(call_id, name, args):
    """构造一条与真实 SDK 结构一致的 tool_call。"""
    return {"id": call_id, "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


def reply(text):
    return {"role": "assistant", "content": text}


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "data" / "tasks.db"
        self.store = TaskStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_returns_real_id_and_defaults(self):
        task = self.store.add_task("写实验报告")
        self.assertEqual(task["id"], 1)
        self.assertEqual(task["due_date"], "")
        self.assertEqual(task["priority"], "normal")
        self.assertEqual(task["status"], "pending")

    def test_list_filters(self):
        self.store.add_task("高优", priority="high")
        self.store.add_task("低优", priority="low")
        self.store.complete_task(2)
        self.assertEqual(len(self.store.list_tasks()), 2)
        self.assertEqual(len(self.store.list_tasks(status="done")), 1)
        self.assertEqual(len(self.store.list_tasks(priority="high")), 1)

    def test_update_whitelist_rejects_unknown_column(self):
        self.store.add_task("原任务")
        with self.assertRaises(ValueError):
            self.store.update_task(1, wrong_field="x")

    def test_update_missing_task_raises(self):
        with self.assertRaises(ValueError):
            self.store.update_task(999, title="不存在")

    def test_complete_is_idempotent(self):
        self.store.add_task("重复完成")
        first = self.store.complete_task(1)
        second = self.store.complete_task(1)
        self.assertEqual(first["status"], "done")
        self.assertEqual(second["status"], "done")

    def test_data_persists_after_reopen(self):
        self.store.add_task("重启后应仍在")
        reopened = TaskStore(self.path)
        titles = [task["title"] for task in reopened.list_tasks()]
        self.assertIn("重启后应仍在", titles)


class ToolsTest(unittest.TestCase):
    def test_unknown_tool(self):
        with self.assertRaises(ValueError):
            validate_args("delete_task", {})

    def test_extra_field_rejected(self):
        with self.assertRaises(ValueError):
            validate_args("add_task", {"title": "x", "unknown": 1})

    def test_bool_id_rejected(self):
        # True 是 int 的子类，必须用 type(...) is int 拦下
        with self.assertRaises(ValueError):
            validate_args("complete_task", {"task_id": True})

    def test_string_id_rejected(self):
        with self.assertRaises(ValueError):
            validate_args("complete_task", {"task_id": "1"})

    def test_invalid_calendar_date_rejected(self):
        with self.assertRaises(ValueError):
            validate_args("add_task", {"title": "x", "due_date": "2030-02-30"})

    def test_date_format_rejected(self):
        with self.assertRaises(ValueError):
            validate_args("add_task", {"title": "x", "due_date": "20300110"})

    def test_priority_enum(self):
        with self.assertRaises(ValueError):
            validate_args("add_task", {"title": "x", "priority": "urgent"})

    def test_update_requires_one_field(self):
        with self.assertRaises(ValueError):
            validate_args("update_task", {"task_id": 1})

    def test_due_range_order(self):
        with self.assertRaises(ValueError):
            validate_args("list_tasks", {"due_from": "2030-02-01",
                                         "due_to": "2030-01-01"})

    def test_execute_returns_ok_payload(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = TaskStore(Path(tmp.name) / "tasks.db")
        result = execute_tool(store, "add_task",
                              json.dumps({"title": "经工具添加"}))
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["title"], "经工具添加")

    def test_execute_bad_json(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = TaskStore(Path(tmp.name) / "tasks.db")
        result = execute_tool(store, "add_task", "not-json")
        self.assertFalse(result["ok"])


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TaskStore(Path(self.tmp.name) / "tasks.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_single_tool_call_then_answer(self):
        model = ScriptedModel([
            {"role": "assistant", "content": "",
             "tool_calls": [tool_call("c1", "add_task",
                                      {"title": "准备Agent实验课",
                                       "due_date": "2030-01-10",
                                       "priority": "high"})]},
            reply("已添加，编号1。"),
        ])
        agent = TaskAgent(model, self.store)
        answer = agent.run_turn("添加任务准备Agent实验课 优先级高 截止2030-01-10")
        self.assertIn("编号1", answer)
        tasks = self.store.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["due_date"], "2030-01-10")
        # 第二次请求必须携带 tool 结果，且 tool_call_id 对齐
        second_context = model.calls[1][0]
        tool_messages = [m for m in second_context if m["role"] == "tool"]
        self.assertEqual(tool_messages[0]["tool_call_id"], "c1")
        self.assertTrue(json.loads(tool_messages[0]["content"])["ok"])

    def test_multiple_calls_in_one_message(self):
        model = ScriptedModel([
            {"role": "assistant", "content": "",
             "tool_calls": [tool_call("c1", "add_task", {"title": "甲"}),
                            tool_call("c2", "add_task", {"title": "乙"})]},
            reply("两个都加好了。"),
        ])
        agent = TaskAgent(model, self.store)
        agent.run_turn("加两个任务")
        self.assertEqual(len(self.store.list_tasks()), 2)

    def test_tool_budget_keeps_pairing(self):
        # 一次性请求 17 次同一工具，超出预算的调用也要回填错误结果
        calls = [tool_call(f"c{i}", "list_tasks", {}) for i in range(17)]
        model = ScriptedModel([
            {"role": "assistant", "content": "", "tool_calls": calls},
            reply("查完了。"),
        ])
        agent = TaskAgent(model, self.store)
        agent.run_turn("查很多次")
        tool_messages = [m for m in agent.messages if m["role"] == "tool"]
        self.assertEqual(len(tool_messages), 17)
        last = json.loads(tool_messages[-1]["content"])
        self.assertFalse(last["ok"])

    def test_step_limit_returns_notice(self):
        # 模型一直要求调工具，步数用尽后应返回收口提示
        model = ScriptedModel([
            {"role": "assistant", "content": "",
             "tool_calls": [tool_call("c1", "list_tasks", {})]}
            for _ in range(6)
        ])
        agent = TaskAgent(model, self.store, max_steps=6)
        answer = agent.run_turn("反复查询")
        self.assertIn("步数上限", answer)

    def test_reset_clears_messages_but_keeps_tasks(self):
        model = ScriptedModel([
            {"role": "assistant", "content": "",
             "tool_calls": [tool_call("c1", "add_task", {"title": "保留任务"})]},
            reply("已添加。"),
        ])
        agent = TaskAgent(model, self.store)
        agent.run_turn("添加任务保留任务")
        agent.reset()
        self.assertEqual(agent.messages, [])
        self.assertEqual(len(self.store.list_tasks()), 1)


class LiveModelRetryTest(unittest.TestCase):
    """网络抖动时模型适配器应重试一次，且不重复执行工具。"""

    def test_timeout_is_retried_once(self):
        import os
        from types import SimpleNamespace

        import httpx
        from openai import APITimeoutError

        from app import LiveModel

        old_key = os.environ.get("DEEPSEEK_API_KEY")
        os.environ["DEEPSEEK_API_KEY"] = "sk-test"

        def restore():
            if old_key is None:
                os.environ.pop("DEEPSEEK_API_KEY", None)
            else:
                os.environ["DEEPSEEK_API_KEY"] = old_key

        self.addCleanup(restore)

        model = LiveModel()
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                # 第一次模拟请求超时
                raise APITimeoutError(
                    request=httpx.Request("POST", "https://api.deepseek.com"))
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(
                    model_dump=lambda **_: {"role": "assistant",
                                            "content": "收到"}))])

        model.client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

        result = model.complete([{"role": "user", "content": "hi"}], [])
        self.assertEqual(result["content"], "收到")
        self.assertEqual(len(calls), 2)


class AcceptanceTest(unittest.TestCase):
    """按教程第 8 章的 6 步验收流程离线走一遍。"""

    def test_six_step_flow(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db_path = Path(tmp.name) / "tasks.db"
        store = TaskStore(db_path)

        # 1. 新增：模型选择 add_task，参数由本地工具真实落库
        model = ScriptedModel([
            {"role": "assistant", "content": "",
             "tool_calls": [tool_call("c1", "add_task",
                                      {"title": "准备Agent实验课",
                                       "due_date": "2030-01-10",
                                       "priority": "high"})]},
            reply("已添加，编号1，截止2030-01-10，优先级高。"),
        ])
        agent = TaskAgent(model, store)
        agent.run_turn("添加任务准备Agent实验课 优先级高 截止2030-01-10")
        tasks = store.list_tasks()
        self.assertEqual(tasks[0]["id"], 1)

        # 2. 查询：list_tasks 能看到刚创建的任务
        result = execute_tool(store, "list_tasks", json.dumps({}))
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["data"]), 1)

        # 3. 修改：只改截止日期，其它字段保持
        result = execute_tool(store, "update_task",
                              json.dumps({"task_id": 1,
                                          "due_date": "2030-01-12"}))
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["due_date"], "2030-01-12")
        self.assertEqual(result["data"]["priority"], "high")

        # 4. 完成：status 变为 done
        result = execute_tool(store, "complete_task",
                              json.dumps({"task_id": 1}))
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"]["status"], "done")

        # 5. /reset 后任务仍在
        agent.reset()
        self.assertEqual(len(store.list_tasks()), 1)

        # 6. 重启（重新打开数据库）后任务仍保留
        reopened = TaskStore(db_path)
        tasks = reopened.list_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["status"], "done")


if __name__ == "__main__":
    unittest.main(verbosity=2)
