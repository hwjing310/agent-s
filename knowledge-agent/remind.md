# knowledge-agent 使用备忘（remind.md）

> 用途：每次回来继续开发或演示前，快速回忆怎么跑、坑在哪、东西在哪。

## 1. 一句话说明

带记忆的个人知识库 Agent：文档入库 → BGE 向量检索（Chroma）→ DeepSeek 工具调用生成带引用回答；LangGraph 检查点做会话持久化，SQLite 存长期偏好。

| 入口 | 启动命令 | 适合 |
|---|---|---|
| 聊天 REPL | `python app.py` | 日常对话、入库（`--ingest` / `--remove`） |

启动前确认工作目录是 `knowledge-agent/`，Python 用 `H:\agent开发\.venv\Scripts\python.exe`。

## 2. 命令行聊天界面说明（app.py）

- 「你：」青色提示符，「助手：」绿色；提问后先显示「思考中…」，回答就绪自动清掉该行。
- 回答下方用暗色列出每条证据：16 位 ref、来源文件、页单元、字符区间、相似度、原文。
- 依赖 ANSI 转义（启动时 `os.system("")` 已兜底），用 Windows Terminal / PowerShell 效果最佳；旧 cmd 若出现乱码转义符，忽略不影响功能。
- `Ctrl+C` 只中断当前轮，不会丢会话；`/exit` 退出，下次同 `--session` 启动自动恢复历史。
- REPL 命令（不需要斜杠）：`help` 看帮助 `new`（新会话）`clear`（删本会话检查点）`memory` `remember 键=值` `forget 键` `baseline 问题`（固定检索基线对照）`exit`（返回主菜单）。
- 会话持久化在 `data/sessions.db`；`/clear` 只删检查点，偏好和知识库保留。
- 入库仍用命令行参数：`python app.py --ingest docs/alice/xxx.md`。

## 3. 配置要点（.env）

| 键 | 当前值 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 明文 Key | **用完到 DeepSeek 后台轮换**；不要提交仓库 |
| `MODEL_NAME` | deepseek-flash | 需账户支持工具调用 |
| `EMBED_MODEL` | BAAI/bge-small-zh-v1.5 | 权重已缓存在 `H:\agent开发\data\models` |
| `MIN_SCORE` | 0.35 | 起步值；漏证据就调低，混入无关资料就调高 |
| `HF_HUB_OFFLINE` | 1 | 权重已在本地，跳过联网检查；**换新模型时必须删掉这行** |
| `HF_HOME` | H:/agent开发/data/models | 指向共享缓存，避免重复下载 |

## 4. 数据位置与重置方法

| 文件/目录 | 内容 | 想清空时 |
|---|---|---|
| `data/chroma/` | 文档向量与片段 | 删目录后重新 `--ingest` |
| `data/preferences.db` | 长期偏好 | 删文件，或界面里逐条删除 |
| `data/sessions.db` | LangGraph 会话检查点 | 删文件，或界面「清除当前会话」 |

注意：删源文件不会自动移除索引，要用 `--remove <source>` 或删 chroma 目录。

## 5. 已经踩过的坑（勿重复排查）

1. **引用校验**：模型偶尔把引用写成 `[ref:xxx]`，`guard_answer` 的正则已兼容该写法（大小写不敏感），提示词里也给了格式示例。若模型再发明新写法，同步改 `assistant.py` 的正则和提示词。
2. **偶发 APITimeoutError**：DeepSeek 网络抖动。`runtime.LiveModel` 已对超时/断连重试一次（重试发生在工具执行前，不会重复写库）。连续失败先跑一条简单请求确认网络。
3. **hf-mirror 限流（HTTP 429，每次干等 40–50 秒）**：`HF_HUB_OFFLINE=1` 已解决。出现「Loading weights」卡住+429 日志就是这个。
4. **索引签名不匹配**：换编码器、revision、分块参数（400/60）任一项都会触发「索引配置不匹配」。正确做法：换一个新的 data 目录（或删掉 chroma 目录）重建，不要新旧向量混用。
5. **pip 直连超时**：本机解析 files.pythonhosted.org 会失败，装包一律加 `-i https://pypi.tuna.tsinghua.edu.cn/simple`。
6. **旧会话引用**：历史轮次里的旧 ref 不能当本轮证据用；知识问题每轮都要重新检索（提示词已约束，但模型不保证遵守，守卫会兜底标注「本轮未检索知识库」）。

## 6. 快速自测清单

改完代码后按顺序验证（之前 26 项自测的浓缩版）：

```powershell
# 1) 入库三个样例文档，各应输出"已索引分块数：1"
python app.py --ingest docs/alice/course.md
python app.py --ingest docs/alice/rag.md
python app.py --ingest docs/alice/memory.md

# 2) 聊天界面："课程总分怎么构成？" | /exit 管道喂入检查
#    - 回答 100 分 + 20/30/50，带暗色证据行
#    - 问"教师的电话号码是多少？" → 明确说没有，不编造
#    - /memory /remember learning_level 测试 /forget learning_level 全程无异常
```

## 7. 历史备注

- 曾短暂做过 Flask 网页版（web.py + index.html），按用户要求改为命令行聊天界面后已删除；教训：`SqliteSaver.from_conn_string(...).__enter__()` 的临时上下文对象会被 GC 导致连接关闭，长生命周期连接应显式 `sqlite3.connect(..., check_same_thread=False)` 后传给 `SqliteSaver`。
- flask 已从 requirements.txt 移除。

## 8. 环境事实

- 依赖装在 `H:\agent开发\.venv`（Python 3.12）：langgraph 1.2.24、chromadb 1.5.9、sentence-transformers、openai、pypdf。
- BGE 权重缓存：`H:\agent开发\data\models`（两个项目共用，勿删）。
- 姊妹项目 `task-agent/`（个人任务管理，教程项目一）与此项目互相独立。
