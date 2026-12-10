"""Agent 工作台：一个入口启动三个助手，并统一运行全部测试。

用法：
    python main.py            # 交互菜单
    python main.py task       # 直接进入任务助手
    python main.py kb         # 直接进入知识库问答
    python main.py shop       # 直接进入电商客服
    python main.py test       # 运行全部测试
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable

# 用子进程而不是同进程导入：三个项目都有同名模块（agent/tools/runtime），
# 同进程会互相覆盖；子进程还能保证任一助手崩溃不影响工作台。
ENTRIES = {
    "task": ("任务助手", "task-agent", "app.py"),
    "kb": ("知识库问答", "knowledge-agent", "app.py"),
    "shop": ("电商客服", "ecommerce-agent", "cli.py"),
}
ALIASES = {"1": "task", "2": "kb", "3": "shop"}

MENU = """
========== Agent 工作台 ==========
  1  任务助手     增删改查待办任务
  2  知识库问答   基于本地资料回答并给出引用
  3  电商客服     售前、订单、售后与人工工单
  t  运行全部测试
  q  退出
==================================
请选择："""


def launch(key):
    name, folder, script = ENTRIES[key]
    path = ROOT / folder / script
    if not path.exists():
        print(f"找不到 {path}")
        return
    print(f"\n正在进入「{name}」…（在助手里输入 exit 返回菜单）\n")
    # 继承当前终端的 stdio，助手保持原有交互体验
    subprocess.run([PY, str(path)], cwd=ROOT / folder)


def run_tests():
    subprocess.run([PY, str(ROOT / "run_tests.py")], cwd=ROOT)


def main():
    try:
        from dotenv import load_dotenv

        # 根目录 .env 是唯一配置来源，子进程自动继承这些环境变量
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    if not os.getenv("DEEPSEEK_API_KEY"):
        print("提示：尚未配置 DEEPSEEK_API_KEY，助手将无法调用模型。")
        print("      复制 .env.example 为 .env 并填入密钥后重新启动。\n")

    arg = (sys.argv[1] if len(sys.argv) > 1 else "").strip().lower()
    if arg in ENTRIES:
        launch(arg)
        return
    if arg in {"test", "tests"}:
        run_tests()
        return

    while True:
        try:
            choice = input(MENU).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n已退出。")
            return
        if choice in {"q", "quit", "exit", "0"}:
            print("已退出。")
            return
        if choice in {"t", "test", "tests"}:
            run_tests()
            continue
        key = ALIASES.get(choice, choice)
        if key in ENTRIES:
            launch(key)
            continue
        print("请输入 1、2、3、t 或 q。")


if __name__ == "__main__":
    main()
