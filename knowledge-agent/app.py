"""命令行入口：配置、入库、移除与聊天式问答。

聊天界面说明：
- 「你：」青色提示符，「助手：」绿色，证据与提示信息用暗色；
- 提问后显示「思考中…」，回答就绪后自动清掉该行再输出正文；
- 依赖 ANSI 转义，Windows 10+ 终端/PowerShell/Windows Terminal 均可。
"""
import argparse
import json
import logging
import os
import sqlite3
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.sqlite import SqliteSaver

from assistant import ask, build_graph
from memory import thread_key, valid_id
from runtime import DATA, ROOT, LiveModel, baseline, resources

# 颜色常量；os.system("") 让旧版 Windows 控制台也启用 ANSI 转义
os.system("")
C = {"bold": "\x1b[1m", "dim": "\x1b[2m", "cyan": "\x1b[36m",
     "green": "\x1b[32m", "red": "\x1b[31m", "reset": "\x1b[0m"}
# 聊天界面里出现这些开头时，按“误输入系统命令”处理
SHELL_WORDS = {"python", "py", "pip", "git", "uvicorn", "cd", "dir", "ls",
               "pytest", "streamlit", "node", "npm", "cls"}
BANNER = f"""{C['bold']}知识库助手{C['reset']}
{C['dim']}直接提问即可；输入 help 看命令，exit 返回菜单。{C['reset']}"""
HELP = ("new 新会话　clear 清空本会话　memory 看偏好　"
        "remember 键=值 保存偏好　forget 键 删除偏好　baseline 问题 对照检索　exit 退出")


def _print_answer(result):
    """输出助手回答与证据列表（暗色），并把引用行染成可读样式。"""
    print(f"{C['green']}助手{C['reset']}：{result['answer']}")
    for row in result["evidence"]:
        meta = (f"[{row['ref']}] {row['source']} "
                f"单元{row['page']} 字符{row['start']}-{row['end']} "
                f"相似度{row['score']}")
        print(f"{C['dim']}  ── {meta}{C['reset']}")
        print(f"{C['dim']}     {row['text']}{C['reset']}")


def _thinking():
    """在当前行显示思考提示，返回清除该行所需的转义序列。"""
    sys.stdout.write(f"{C['dim']}助手：思考中…{C['reset']}")
    sys.stdout.flush()


def _clear_line():
    sys.stdout.write("\r\x1b[2K")
    sys.stdout.flush()


def _chat(saver, index, prefs, user, session):
    graph = build_graph(LiveModel(), index, prefs, saver)
    print(BANNER)
    while True:
        try:
            question = input(f"{C['cyan']}你{C['reset']}：").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        # 这里是聊天界面，系统命令不会被执行；直接提示，避免误发给模型
        if question.split()[0].lower() in SHELL_WORDS:
            print(f"{C['dim']}这里是聊天界面，不能执行系统命令。"
                  f"输入 exit 返回菜单，在菜单里选 t 运行测试。{C['reset']}")
            continue
        if question.lower() in {"exit", "q"}:
            break
        try:
            head, _, rest = question.partition(" ")
            cmd = head.lstrip("/").lower()
            if cmd == "help":
                print(f"{C['dim']}{HELP}{C['reset']}")
            elif cmd == "new":
                session = uuid.uuid4().hex
                print(f"{C['dim']}新会话：{session}{C['reset']}")
            elif cmd == "clear":
                saver.delete_thread(thread_key(user, session))
                print(f"{C['dim']}已删除当前会话检查点，长期偏好保留。{C['reset']}")
            elif cmd == "memory":
                memory = prefs.all(user)
                if not memory:
                    print(f"{C['dim']}暂无长期偏好。{C['reset']}")
                for key, value in memory.items():
                    print(f"{C['dim']}  {key} = {value}{C['reset']}")
            elif cmd == "remember" and "=" in rest:
                key, _, value = rest.partition("=")
                prefs.save(user, key.strip(), value.strip())
                print(f"{C['dim']}偏好已保存。再次保存同一键会更新。{C['reset']}")
            elif cmd == "forget" and rest.strip():
                prefs.forget(user, rest.strip())
                print(f"{C['dim']}长期偏好已删除；历史会话不会自动删除。{C['reset']}")
            elif cmd == "baseline" and rest.strip():
                # 固定检索基线，用于对照 Agent 的回答
                _thinking()
                result = baseline(LiveModel(), index, rest.strip())
                _clear_line()
                _print_answer(result)
            else:
                _thinking()
                result = ask(graph, index, user, session, question)
                _clear_line()
                _print_answer(result)
        except KeyboardInterrupt:
            _clear_line()
            print(f"{C['red']}已中断本轮。会话历史保留。{C['reset']}")
        except Exception as exc:
            _clear_line()
            # 只记录异常类型，不输出 API 密钥等敏感信息
            logging.error("操作失败 type=%s", type(exc).__name__)
            if isinstance(exc, sqlite3.OperationalError):
                print(f"{C['red']}数据库正被其他进程占用。"
                      f"请关闭其他助手窗口后重试。{C['reset']}")
            else:
                print(f"{C['red']}操作未完成（{type(exc).__name__}）。"
                      f"请核对命令参数、配置、资料或服务状态。{C['reset']}")
    print(f"{C['dim']}已退出。会话已保存，下次启动同会话可继续。{C['reset']}")


def main():
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", default="alice")
    parser.add_argument("--session", default="demo")
    parser.add_argument("--ingest", type=Path)
    parser.add_argument("--remove")
    args = parser.parse_args()
    user, session = valid_id(args.user), valid_id(args.session)
    index, prefs = resources(user)
    docs = ROOT / "docs" / user
    docs.mkdir(parents=True, exist_ok=True)
    # 入库路径必须位于 docs/当前用户 内，不能越过资料根目录
    if args.ingest:
        print("已索引分块数：", index.ingest(args.ingest, docs))
        index.close()
        return
    if args.remove:
        index.remove(args.remove)
        print("已移除索引。源文件与历史对话保留。")
        index.close()
        return

    # 显式连接并设置 busy timeout，多个进程同时打开时避免 database is locked
    conn = sqlite3.connect(str(DATA / "sessions.db"),
                           check_same_thread=False, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        _chat(SqliteSaver(conn), index, prefs, user, session)
    finally:
        conn.close()
    index.close()


if __name__ == "__main__":
    main()
