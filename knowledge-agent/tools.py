"""工具定义与本地参数校验：两个只读工具。"""
import json
import logging


TOOLS = [{"type": "function", "function": {
    "name": "search_knowledge", "description": "检索当前用户的知识库并返回证据",
    "parameters": {"type": "object", "properties": {
        "query": {"type": "string", "description": "独立完整的问题，最多200字符"},
        "k": {"type": "integer", "minimum": 1, "maximum": 6}},
        "required": ["query"], "additionalProperties": False}
}}, {"type": "function", "function": {
    "name": "list_documents", "description": "列出当前用户已索引的文档",
    "parameters": {"type": "object", "properties": {},
                   "required": [], "additionalProperties": False}
}}]


def execute_tool(index, name, arguments):
    try:
        args = json.loads(arguments)
        if not isinstance(args, dict):
            raise ValueError("参数必须为JSON对象")
        if name == "search_knowledge":
            if set(args) - {"query", "k"}:
                raise ValueError("包含未定义参数")
            query, k = args.get("query"), args.get("k", 4)
            if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200:
                raise ValueError("检索问题须为1至200字符")
            # 用 type(...) is int 拒绝布尔值 True 被当成 1
            if type(k) is not int or not 1 <= k <= 6:
                raise ValueError("k须为1至6的整数")
            data = index.search(query.strip(), k)
        elif name == "list_documents" and not args:
            data = index.list_documents()
        else:
            raise ValueError("未知工具或不合法参数")
        return {"ok": True, "data": data}
    except (ValueError, TypeError) as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:
        logging.error("检索工具异常 type=%s", type(exc).__name__)
        return {"ok": False, "error": "检索服务暂不可用"}
