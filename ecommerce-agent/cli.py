"""电商客服命令行入口。

启动前先运行业务服务：
    python -m uvicorn backend:create_app --factory --host 127.0.0.1 --port 8000
"""
import os
import uuid
from pathlib import Path

import httpx
from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver

from agent import ask, build_graph
from gateway import BusinessError, Gateway
from runtime import LiveModel, make_index
from tools import ToolCatalog

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "frontend"

HELP = "直接提问即可。命令：drafts 草稿  requests 我的申请  confirm <草稿ID> 确认提交  new 新会话  exit 返回菜单"


def _print_answer(state):
    print("客服：" + (state.get("answer") or "（无回答）"))
    for item in state.get("evidence") or []:
        meta = item.get("source", "") if isinstance(item, dict) else str(item)
        print(f"  来源：{meta}")
    for draft in state.get("draft_ids") or []:
        print(f"  待确认草稿：{draft}  → 输入 confirm {draft}")
    for receipt in state.get("receipts") or []:
        print(f"  已提交：{receipt}")


def main():
    # 项目内 .env 优先，根目录 .env 仅作补缺，避免两处令牌不一致导致 401
    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT.parent / ".env")
    base = os.getenv("API_BASE", "http://127.0.0.1:8000")
    token = os.getenv("DEMO_BOB_TOKEN" if "--bob" in os.sys.argv
                      else "DEMO_ALICE_TOKEN", "")
    if not token:
        print("缺少演示令牌：请在 .env 配置 DEMO_ALICE_TOKEN / DEMO_BOB_TOKEN")
        return
    client = httpx.Client(base_url=base, timeout=30.0,
                          headers={"Authorization": f"Bearer {token}"})
    try:
        client.get("/health").raise_for_status()
    except Exception:
        print(f"业务服务不可达（{base}）。请先运行：")
        print("  python -m uvicorn backend:create_app --factory --port 8000")
        client.close()
        return

    gateway = Gateway(client)
    index = make_index()
    catalog = ToolCatalog(gateway, index)
    DATA.mkdir(parents=True, exist_ok=True)
    print(f"电商客服已启动（用户 {gateway.user}）。{HELP}")

    session = uuid.uuid4().hex
    # 检查点持久化，重启后同一会话仍可续聊
    with SqliteSaver.from_conn_string(str(DATA / "sessions.db")) as saver:
        graph = build_graph(LiveModel(), catalog, saver)
        while True:
            try:
                text = input("你：").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n已退出。")
                break
            if not text:
                continue
            head, _, rest = text.partition(" ")
            head = head.lower()
            if head in {"python", "py", "pip", "git", "uvicorn",
                        "cd", "dir", "ls", "pytest", "node", "npm"}:
                print("这里是聊天界面，不能执行系统命令。输入 exit 返回菜单。")
                continue
            if head in {"exit", "q"}:
                break
            if head == "help":
                print(HELP)
                continue
            if head == "new":
                session = uuid.uuid4().hex
                print("已新建会话。")
                continue
            if head == "drafts":
                for row in gateway.drafts():
                    print(f"  {row['id']}  {row['kind']}  {row['status']}")
                continue
            if head == "requests":
                for row in gateway.requests():
                    print(f"  {row.get('request_id')}  {row.get('kind')}  {row.get('status')}")
                continue
            if head == "confirm":
                draft_id = rest.strip()
                if not draft_id:
                    print("用法：confirm <草稿ID>")
                    continue
                try:
                    # 幂等键固定等于草稿ID，重复确认返回同一申请
                    result = client.post(f"/drafts/{draft_id}/confirm",
                                         headers={"Idempotency-Key": draft_id})
                    result.raise_for_status()
                    data = result.json()
                    print(f"已提交：{data.get('request_id')} 状态 {data.get('status')}")
                except BusinessError as exc:
                    print(f"提交失败：{exc.message}")
                except httpx.HTTPStatusError as exc:
                    print(f"提交失败：HTTP {exc.response.status_code}")
                continue
            try:
                _print_answer(ask(graph, catalog, session, text))
            except BusinessError as exc:
                print(f"业务拒绝：{exc.message}")
            except ValueError as exc:
                print(f"提示：{exc}")
            except Exception as exc:
                print(f"请求未完成（{type(exc).__name__}），请稍后重试。")

    index.close()
    client.close()


if __name__ == "__main__":
    main()
