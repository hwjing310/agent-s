# 电商智能客服 Agent（实验三）

模拟电商客服 Agent：在可核验的业务边界内完成售前咨询、订单查询、故障排查、退货受理与人工工单。教学服务不连接真实商家、物流、退款渠道或人工坐席，所有商品、客户、金额与政策均为明示的模拟设置。

核心边界：

- **鉴权**：服务端根据 Bearer 令牌确定用户，模型不能通过自然语言或工具参数改变身份。
- **草稿 / 提交分离**：Agent 只能生成服务端草稿（`prepared`），提交必须由模型之外的确认客户端发起。
- **幂等**：确认接口以草稿 ID 为幂等键，重复确认返回同一申请编号。
- **事务**：申请写入、草稿状态更新与审计记录在同一事务中提交。
- **RAG**：公开资料入 Chroma，回答必须引用本轮证据的 16 位编号。

## 目录结构

```text
ecommerce-agent/
├─ schemas.py          请求模型与工具参数
├─ database.py         规则、事务、幂等与模拟数据
├─ backend.py          鉴权与 HTTP 接口（FastAPI）
├─ gateway.py          已鉴权业务客户端
├─ tools.py            模型可用工具白名单
├─ agent.py            LangGraph 状态编排与收尾
├─ documents.py        资料解析分块
├─ knowledge.py        BGE 编码与 Chroma 索引
├─ runtime.py          模型适配与共享公开知识
├─ ingest.py           资料入库入口
├─ probe_api.py        人工操作的 API 检查脚本
├─ ui.py               Streamlit 聊天与独立确认页面
├─ test_system.py      业务与 Agent 测试
├─ test_index.py       索引测试
├─ knowledge_docs/     公开资料（product / policy / handoff）
├─ requirements.txt    完整依赖
├─ requirements-api.txt 仅业务 API 依赖
├─ requirements-lock.txt 实际验收环境锁定
├─ Dockerfile / Dockerfile.api / compose.yaml
└─ .env.example        配置模板（真实 .env 不入库）
```

## 安装

```powershell
# 完整依赖（含 BGE、LangGraph、Streamlit）
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 或只学业务 API
.\.venv\Scripts\python.exe -m pip install -r requirements-api.txt httpx==0.28.1
```

## 配置

```powershell
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(24))"   # 执行两次
```

把两次生成的令牌分别填入 `DEMO_ALICE_TOKEN` / `DEMO_BOB_TOKEN`，`DEEPSEEK_API_KEY` 填入自己的模型密钥。

> **密钥管理**：`.env` 已列入 `.gitignore` 与 `.dockerignore`，不会进入仓库或镜像。仓库只保留 `.env.example` 中的 `replace_with_*` 占位符。令牌只提供给后端，模型密钥只提供给前端。

## 启动顺序

```powershell
# 1) 业务服务
.\.venv\Scripts\python.exe -m uvicorn backend:create_app --factory --host 127.0.0.1 --port 8000

# 2) 入库公开资料（另开终端）
.\.venv\Scripts\python.exe ingest.py

# 3) 客服页面
.\.venv\Scripts\python.exe -m streamlit run ui.py --server.address 127.0.0.1
```

访问 http://127.0.0.1:8501 。API 检查脚本：

```powershell
.\.venv\Scripts\python.exe probe_api.py   # 输入 Alice 令牌时不回显，核对后输入 CONFIRM
```

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 探活 |
| GET | `/me` | 当前身份 |
| GET | `/products?q=` | 商品检索（必有查询词） |
| GET | `/orders` | 当前客户订单 |
| GET | `/orders/{id}` | 订单详情（他人订单 404） |
| GET | `/orders/{id}/logistics` | 物流 |
| GET | `/orders/{id}/eligibility` | 退货资格 |
| POST | `/drafts` | 生成退货 / 人工草稿 |
| GET | `/drafts`、`/drafts/{id}` | 草稿列表 / 详情 |
| POST | `/drafts/{id}/confirm` | 确认提交（`Idempotency-Key` 必须等于草稿 ID） |
| GET | `/requests`、`/requests/{id}` | 我的申请 / 状态 |

## 测试

```powershell
.\.venv\Scripts\python.exe -m unittest test_system.py test_index.py
```

41 项自动测试，覆盖鉴权隔离、草稿与提交分离、幂等重放、金额取实付、工具预算、引用校验与会话线程隔离。详见 [ACCEPTANCE.md](ACCEPTANCE.md)。

## Docker

```powershell
docker compose config
docker compose build
docker compose up -d backend
docker compose run --rm frontend python ingest.py
docker compose up -d frontend
```

后端镜像只装业务依赖；前端镜像包含模型与知识库依赖。业务库与前端索引分开挂载，权重缓存使用独立命名卷。**本仓库未实际构建镜像**，Dockerfile 为待验证的部署配置。

## 验证范围

- 本地 41 项自动测试：真实 FastAPI、SQLite、LangGraph、Chroma；模型回复与检索向量使用测试替身。
- 业务 API 手工检查脚本：已在本机真实运行（健康检查、鉴权、订单隔离、草稿、确认、幂等、跨用户 404）。
- **真实 BGE 权重与 DeepSeek 模型、Streamlit 页面、Docker 构建、真实支付/物流渠道未执行集成验收。**
- 结论：**程序测试通过，模型与页面待验收。**

## 已知限制

- 只覆盖单个 SQLite 库的事务；跨支付、库存、物流需要持久任务、Outbox 或对账机制。
- 每个订单最多一条退货申请；重新申请需另行设计状态机。
- 草稿 15 分钟有效，过期草稿不会后台自动清理。
- 人工工单只登记到本地模拟队列，不代表真人已接管。
