# Agent 工作台

三个可独立运行、也可统一入口启动的 Agent 练习项目，共用一套配置与测试入口。

| 助手 | 能力 | 技术要点 |
|---|---|---|
| 任务助手 | 自然语言增删改查待办任务 | SQLite、工具调用循环、参数校验 |
| 知识库问答 | 基于本地资料回答并给出引用 | BGE 向量检索、Chroma、LangGraph 检查点、长期偏好 |
| 电商客服 | 售前咨询、订单查询、售后受理、人工工单 | FastAPI 鉴权、草稿/提交分离、幂等确认、事务 |

## 快速开始

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

Copy-Item .env.example .env      # 填入 DEEPSEEK_API_KEY 和两个演示令牌
python main.py                   # 打开工作台菜单
```

工作台菜单只有四个选项：

```text
  1  任务助手
  2  知识库问答
  3  电商客服
  t  运行全部测试
  q  退出
```

也可以直接进入某个助手：

```powershell
python main.py task    # 任务助手
python main.py kb      # 知识库问答
python main.py shop    # 电商客服
python main.py test    # 全部测试
```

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
python -m uvicorn backend:create_app --factory --host 127.0.0.1 --port 8000
```

然后回到根目录 `python main.py shop`。首次使用需入库公开资料：

```powershell
cd ecommerce-agent
python ingest.py
```

## 测试

```powershell
python run_tests.py
```

当前结果：**82 项全部通过**。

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
