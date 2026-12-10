"""工具层：定义模型可见的工具 Schema，并做本地参数校验与执行分发。"""
import json
import logging
import re
import sqlite3
from datetime import date


def tool(name, description, properties, required=()):
    # 统一的工具 Schema 构造器：additionalProperties=False 表示不接受未定义字段
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object",
                       "properties": properties,
                       "required": list(required),
                       "additionalProperties": False}
    }}


def text(description):
    return {"type": "string", "description": description}


def choice(values):
    return {"type": "string", "enum": values}


TITLE = text("任务名称，去除首尾空白后1至100字符")
DUE = text("YYYY-MM-DD；空字符串表示不设截止日期")
PRIORITY = choice(["low", "normal", "high"])
ID = {"type": "integer", "minimum": 1}
# 暴露给模型选择的工具清单
TOOLS = [
    tool("add_task", "新增一个任务", {
        "title": TITLE, "due_date": DUE,
        "priority": PRIORITY}, ["title"]),
    tool("list_tasks", "查询任务；无匹配时返回空列表", {
        "status": choice(["all", "pending", "done"]),
        "priority": choice(["all", "low", "normal", "high"]),
        "due_from": DUE, "due_to": DUE}),
    tool("update_task", "按任务ID修改至少一个字段", {
        "task_id": ID, "title": TITLE, "due_date": DUE,
        "priority": PRIORITY}, ["task_id"]),
    tool("complete_task", "按任务ID标记完成，可重复调用", {
        "task_id": ID}, ["task_id"])
]
SCHEMAS = {item["function"]["name"]:
           item["function"]["parameters"] for item in TOOLS}


# 本地校验拒绝未知工具、额外字段、无效ID、日期和优先级。
def validate_args(name, args):
    if name not in SCHEMAS:
        raise ValueError("未知工具")
    if not isinstance(args, dict):
        raise ValueError("参数必须是JSON对象")
    schema = SCHEMAS[name]
    properties = schema["properties"]
    if set(args) - set(properties):
        raise ValueError("包含未定义的参数")
    if set(schema["required"]) - set(args):
        raise ValueError("缺少必要参数")
    for key, value in args.items():
        rule = properties[key]
        if rule["type"] == "integer":
            # 用 type(...) is int 严格判定：布尔 True 是 int 子类，必须拒绝
            if type(value) is not int or value < 1:
                raise ValueError("任务ID必须为正整数")
        elif not isinstance(value, str):
            raise ValueError(f"{key}必须是字符串")
        if "enum" in rule and value not in rule["enum"]:
            raise ValueError(f"{key}取值不合法")
        if key == "title":
            if not 1 <= len(value.strip()) <= 100:
                raise ValueError("任务名称长度应为1至100字符")
            args[key] = value.strip()
        # 先查格式再用 date.fromisoformat 验证真实日历日期（拦截 2030-02-30）
        if key in {"due_date", "due_from", "due_to"} and value:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError("日期应为YYYY-MM-DD")
            date.fromisoformat(value)
    if name == "update_task" and len(args) == 1:
        raise ValueError("至少提供一个需要修改的字段")
    if args.get("due_from") and args.get("due_to"):
        if args["due_from"] > args["due_to"]:
            raise ValueError("开始日期不能晚于结束日期")


# 追加执行分发函数。此处完成该文件。
def execute_tool(store, name, arguments):
    try:
        args = json.loads(arguments)
        validate_args(name, args)
        # 仅允许注册过的工具，禁止eval或执行模型生成的代码。
        functions = {
            "add_task": store.add_task,
            "list_tasks": store.list_tasks,
            "update_task": store.update_task,
            "complete_task": store.complete_task
        }
        data = functions[name](**args)
        return {"ok": True, "data": data}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    except sqlite3.Error:
        logging.error("数据库操作失败")
        return {"ok": False, "error": "数据库操作失败，请稍后重试"}
