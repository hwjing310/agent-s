"""应用层：配置加载、模型适配与命令行入口。"""
import logging
import os
from pathlib import Path

from agent import TaskAgent
from store import TaskStore


ROOT = Path(__file__).resolve().parent


class LiveModel:
    def __init__(self):
        # 延迟导入，让离线测试无需API密钥及网络依赖。
        from openai import OpenAI
        key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        if not key or key == "replace_with_your_key":
            raise ValueError("请先在.env中设置DEEPSEEK_API_KEY")
        self.model = os.getenv("MODEL_NAME", "deepseek-flash")
        self.client = OpenAI(
            api_key=key, base_url="https://api.deepseek.com",
            timeout=30.0, max_retries=0
        )

    def complete(self, messages, tools):
        from openai import APIConnectionError, APITimeoutError
        # 超时/断连只影响本次模型请求，此时本地工具尚未执行，
        # 重试一次不会重复写库，可以安全兜住偶发网络抖动。
        for attempt in range(2):
            try:
                # 关闭思考模式，聚焦基础工具调用
                response = self.client.chat.completions.create(
                    model=self.model, messages=messages, tools=tools,
                    extra_body={"thinking": {"type": "disabled"}}
                )
                break
            except (APITimeoutError, APIConnectionError):
                if attempt == 1:
                    raise
        return response.choices[0].message.model_dump(
            exclude_none=True, include={"role", "content", "tool_calls"}
        )


def main():
    from dotenv import load_dotenv
    from openai import APIError
    load_dotenv(ROOT / ".env")
    # 默认只显示警告；排查问题时设置 LOG_LEVEL=INFO 可看到请求与工具调用明细
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "WARNING").upper(),
                        format="%(levelname)s %(message)s")
    agent = TaskAgent(LiveModel(), TaskStore(ROOT / "data" / "tasks.db"))
    print("任务助手已启动。直接说要做什么；输入 help 看命令，exit 返回菜单。")
    while True:
        try:
            text = input("你：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            break
        if not text:
            continue
        if text.split()[0].lower() in {"python", "py", "pip", "git", "uvicorn",
                                       "cd", "dir", "ls", "pytest", "node", "npm"}:
            print("这里是聊天界面，不能执行系统命令。输入 exit 返回菜单。")
            continue
        if text.lower() in {"exit", "/exit", "q"}:
            break
        if text.lower() in {"help", "/help"}:
            print("reset 清空本会话（保留任务）　exit 返回菜单")
            continue
        if text.lower() in {"reset", "/reset"}:
            agent.reset()
            print("会话已清空，任务数据保留。")
            continue
        if not text:
            continue
        try:
            print("助手：" + agent.run_turn(text))
        except APIError as exc:
            # 请求失败时不要盲目重试，先让用户查询，避免重复新增
            logging.error("模型请求失败 type=%s", type(exc).__name__)
            print("请求失败。已有任务操作可能成功，请先查询，勿直接重复新增。")
            agent.reset()


if __name__ == "__main__":
    main()
