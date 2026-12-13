# Agent 工作台

三个可独立运行、也可统一入口启动的 Agent 练习项目，共用一套配置与测试入口。

| 助手 | 能力 | 技术要点 |
|---|---|---|
| 任务助手 | 自然语言增删改查待办任务 | SQLite、工具调用循环、参数校验 |
| 知识库问答 | 基于本地资料回答并给出引用 | BGE 向量检索、Chroma、LangGraph 检查点、长期偏好 |
| 电商客服 | 售前咨询、订单查询、售后受理、人工工单 | FastAPI 鉴权、草稿/提交分离、幂等确认、事务 |

## 演示视频

[软件演示.mp4](软件演示.mp4)（约 2 分钟）依次演示三个助手的真实运行，共 13 轮问答：

| 时间 | 内容 |
|---|---|
| 0:00 | 工作台菜单，**按 1** 进入任务助手 |
| 0:05 | 连续新增两个任务（高/中优先级、不同截止日期） |
| 0:28 | 列出任务（表格） |
| 0:42 | 修改任务 2 的截止日期为 2030-02-10 |
| 0:56 | 把任务 1 标记为完成，再列出确认状态已变 |
| 1:10 | **按 2** 进入知识库问答：课程总分构成（带引用） |
| 1:22 | RAG 分块参数初值（400/60/4，带引用） |
| 1:34 | 短期记忆与长期记忆的区别（带引用） |
| 1:44 | 作业提交材料清单（带引用） |
| 1:52 | **按 3** 进入电商客服：耳机推荐（商品检索） |
| 2:00 | 查询订单 A100 状态与金额 |
| 2:08 | 申请退货，先做资格校验并询问退货原因（草稿需人工确认） |

视频中的问答均为真实 DeepSeek 调用、真实 SQLite 与向量检索结果，未使用预设脚本。

## 快速开始（按顺序执行，共 5 步）

前提：机器上有可用的 Python 3.10+。**先验证**：

```powershell
python --version
```

- 显示版本号（如 `Python 3.12.x`）→ 继续。
- **没有任何输出**、或弹出 Microsoft Store → 你的 `python` 是商店占位程序（Windows 自带假命令）。到 **设置 → 应用 → 高级应用设置 → 应用执行别名**，关闭 `python.exe` 和 `python3.exe` 两项，再安装 python.org 的 Python（安装时勾选 **Add python.exe to PATH**）。
- `py --version` 报 `Unable to create process` → py 启动器指向了已卸载的 Python，同样按上一条安装。

> 只要本项目目录下已有 `.venv` 文件夹，即使系统 `python` 损坏，也能用 `.\.venv\Scripts\python.exe` 完成一切（下文所有命令都按此写法，不依赖系统 python）。

### 第 1 步：获取代码，进入项目目录

```powershell
git clone https://github.com/hwjing310/agent-s.git
cd agent-s
```

下载 ZIP 的解压后进入解压目录。**之后每一步都在这个目录执行**，PowerShell 提示符应以 `...\agent-s>` 结尾。

### 第 2 步：建虚拟环境，装依赖

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

- 第 1 行没任何输出就返回 → `python` 是商店占位程序，按"前提"修复（本机已装好 Python 的话也可以直接用它的完整路径执行）。
- 结束时看到大量 `Successfully installed ...` 即成功（需几分钟）。

### 第 3 步：写配置文件

```powershell
Copy-Item .env.example .env
notepad .env
```

在记事本里改三处后保存：

| 键 | 填什么 |
|---|---|
| `DEEPSEEK_API_KEY` | 你的 DeepSeek API Key（必须） |
| `DEMO_ALICE_TOKEN` | 任意一串随机字符（如 `alice-token-123`） |
| `DEMO_BOB_TOKEN` | 另一串随机字符（与 Alice 的不同即可） |

### 第 4 步：启动工作台 ← 多数"启动不了"是漏了这一步

```powershell
.\.venv\Scripts\python.exe main.py
```

**必须看到下面的菜单才算启动成功：**

```text
========== Agent 工作台 ==========
  1  任务助手     增删改查待办任务
  2  知识库问答   基于本地资料回答并给出引用
  3  电商客服     售前、订单、售后与人工工单
  t  运行全部测试
  q  退出
==================================
请选择：
```

### 第 5 步：在菜单里按数字

输入 `1` / `2` / `3` 回车进入对应助手；`t` 跑测试；`q` 退出。

> ⚠️ **常见误解**：装完依赖后直接在 PowerShell 提示符（`PS C:\...>`）下敲 `1` 是**无效的**——那只是 PowerShell 在回显数字，不是工作台。先运行 `main.py`，等菜单出现，再按数字。

也可以跳过菜单直接进入（把 `python` 换成 `.\.venv\Scripts\python.exe` 更可靠）：

```powershell
.\.venv\Scripts\python.exe main.py task    # 任务助手
.\.venv\Scripts\python.exe main.py kb      # 知识库问答
.\.venv\Scripts\python.exe main.py shop    # 电商客服（需先看下文"电商客服额外依赖"）
.\.venv\Scripts\python.exe main.py test    # 全部测试
```

## 启动不了？对照这张表

| 现象 | 原因 | 解决 |
|---|---|---|
| `python main.py` **没有任何输出就返回** | `python` 是 Microsoft Store 占位程序（假命令） | 用 `.\.venv\Scripts\python.exe main.py`；根治：设置→应用→应用执行别名，关闭 python.exe/python3.exe 后安装 python.org 的 Python |
| `py --version` 报 `Unable to create process` | py 启动器指向已卸载的 Python | 不用 `py`，改用 `.\.venv\Scripts\python.exe`；或重装 python.org 的 Python |
| 在 `PS ...>` 提示符下按 `1` 没反应 | 还没运行 `main.py` | 先运行 `.\.venv\Scripts\python.exe main.py`，看到菜单后再按数字 |
| `.\.venv\Scripts\pip 无法识别...` | 虚拟环境没建成 | 重跑 `python -m venv .venv`（确认无静默失败）；仍失败用 `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` |
| `找不到路径 ...\.env.example` | 不在项目目录 | `cd` 到含 `main.py` 的目录（提示符应为 `...\agent-s>`） |
| 启动后提示"尚未配置 DEEPSEEK_API_KEY" | .env 没填 | `notepad .env` 填真实 Key，保存后重新启动 |
| 知识库回答"没有相关资料" | 公开资料未入库 | `cd knowledge-agent` 后运行 `..\.venv\Scripts\python.exe app.py --ingest docs\alice\course.md`（其余两篇同理），再回菜单 |
| 电商客服提示"业务服务不可达" | 后端服务没启动 | 另开终端运行下文 uvicorn 命令 |
| `database is locked` / 数据库被占用 | 同时开了多个助手窗口 | 关掉其他窗口后重试 |
| `python 不是内部或外部命令` | Python 未装或不在 PATH | 装 Python 3.10+，安装时勾选 Add python.exe to PATH |

在任一助手里，**直接说人话即可**；只有四个简单命令：

| 命令 | 作用 |
|---|---|
| `help` | 看当前助手支持什么 |
| `new` | 新建会话 |
| `reset` / `clear` | 清空当前会话（保留数据） |
| `exit` | 返回工作台菜单 |

> 助手内部是聊天界面，**不能执行 `python`、`git` 等系统命令**；需要跑测试请 `exit` 返回菜单后选 `t`。误输入时助手会直接提示，不会发给模型。

## 电商客服额外依赖

电商客服需要先启动业务服务（另开终端）：

```powershell
cd ecommerce-agent
..\.venv\Scripts\python.exe -m uvicorn backend:create_app --factory --host 127.0.0.1 --port 8000
```

注意：进入子目录后，虚拟环境在**上一层**，所以是 `..\.venv`（一个 `..`），不是 `..\..\.venv`。

然后回到根目录 `.\.venv\Scripts\python.exe main.py shop`。首次使用需入库公开资料：

```powershell
cd ecommerce-agent
..\.venv\Scripts\python.exe ingest.py
```

## 测试

```powershell
.\.venv\Scripts\python.exe run_tests.py
```

逐项打印每个用例的名称与结果，最后汇总。当前结果：**82 项全部通过**。

| 测试集 | 数量 | 覆盖 |
|---|---|---|
| `task-agent/test_project.py` | 24 | 存储、工具校验、调用循环、重试、端到端验收 |
| `knowledge-agent/test_kb.py` | 17 | 文档分块与引用稳定性、长期偏好、用户隔离、ID 校验 |
| `ecommerce-agent/test_system.py` + `test_index.py` | 41 | 鉴权隔离、草稿≠提交、幂等重放、事务回滚、索引签名 |

## 目录结构

```text
.
├─ main.py                     统一入口（子进程调度，避免同名模块冲突）
├─ run_tests.py                统一测试入口，汇总三套结果
├─ requirements.txt            合并依赖
├─ .env.example                配置模板（真实 .env 不入库）
├─ .github/workflows/ci.yml    推送即跑 82 项测试
├─ task-agent/                 个人任务管理
├─ knowledge-agent/            带记忆的知识库问答
│  └─ knowledge_docs/          公开资料
└─ ecommerce-agent/            电商智能客服
   ├─ knowledge_docs/          商品与政策资料
   ├─ Dockerfile / compose.yaml
   └─ ACCEPTANCE.md            41 项自动 + 50 项人工验收记录
```

## 配置与安全

- 根目录 `.env` 是唯一配置来源，三个助手均从环境变量读取。
- `.env`、各项目 `data/`、`*.db` 已列入 `.gitignore`，不会进入仓库。
- 仓库中只保留 `.env.example` 的 `replace_with_*` 占位符。
- 电商客服的演示令牌只提供给后端，模型密钥只提供给前端。

## 说明

- 三个项目存在同名模块（`agent.py`、`tools.py`、`runtime.py`），因此 `main.py` 用子进程分别启动，而不是在同一进程内导入。
- 所有助手共用同一份向量模型缓存；离线环境可设置 `HF_HUB_OFFLINE=1` 复用本地权重。
- 教学模拟数据不连接真实商家、物流、退款或人工坐席。
