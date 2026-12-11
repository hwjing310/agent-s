"""统一测试入口：依次运行三个项目的测试集并汇总结果。

用法：python run_tests.py
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable

# 每个项目一条命令；-v 逐项打印每个用例的名称与结果
SUITES = [
    ("任务助手", "task-agent",
     ["-m", "unittest", "-v", "test_project.py"]),
    ("知识库问答", "knowledge-agent",
     ["-m", "unittest", "-v", "test_kb.py"]),
    ("电商客服", "ecommerce-agent",
     ["-m", "unittest", "-v", "test_system.py", "test_index.py"]),
]


def main():
    total = passed = failed = 0
    failures = []
    for name, folder, args in SUITES:
        print(f"\n{'=' * 46}\n▶ {name}\n{'=' * 46}")
        workdir = ROOT / folder
        if not (workdir / args[-1]).exists():
            print(f"跳过：找不到 {workdir / args[-1]}")
            continue
        proc = subprocess.run([PY, *args], cwd=workdir,
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        output = (proc.stderr or "") + (proc.stdout or "")
        # 逐项用例名 + 结果都要展示；只在异常超长时截尾
        print(output.strip()[-8000:] or "（无输出）")
        match = re.search(r"Ran (\d+) tests", output)
        count = int(match.group(1)) if match else 0
        total += count
        if proc.returncode == 0:
            passed += count
            print(f"✔ {name}：{count} 项通过")
        else:
            failed += count
            failures.append(name)
            print(f"✘ {name}：存在失败")

    print(f"\n{'=' * 46}\n汇总：共 {total} 项，通过 {passed} 项，失败 {failed} 项")
    if failures:
        print("失败项目：" + "、".join(failures))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
