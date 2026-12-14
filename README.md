# Fin-Agent

基于大模型的多市场（美股 / A股 / 港股）财报分析智能体。

- 自动获取上市公司财报
- 财务指标识别、提取与计算
- 财务风险信号识别
- 财报问答 Chatbot（RAG）
- 会计准则（US GAAP / HKFRS / CAS）讲解

首期示例行业：新能源汽车（特斯拉 / 小米 / 比亚迪，2025年报）。

详细设计方案见 [`docs/DESIGN.md`](docs/DESIGN.md)。

> 本项目仅用于财报信息整理与教育/研究目的，不构成任何投资建议。

## 技术栈

- **LLM**：Google Gemini（`gemini-2.5-flash`，免费层，部署范围美国/新加坡）— 曾尝试 Qwen/GLM/DeepSeek，详见 `docs/DESIGN.md` 第6节的切换记录
- **Agent 编排**：LangChain + LangGraph
- **后端**：FastAPI
- **前端**：Next.js
- **财报解析**：PyMuPDF / pdfplumber
- **向量检索（RAG）**：Gemini `gemini-embedding-001` 向量 + NumPy 文件索引（`data/index/`，已提交，服务器无需向量数据库），问答 Agent 用 `langchain-google-genai`（原生 Gemini 工具调用，OpenAI 兼容层不支持多轮 tool call）

## 本地运行

需要 Python 3.13、Node 20.9+，以及在 `.env`（参照 `.env.example`）里填好 `GEMINI_API_KEY`。

```bash
# 首次：安装依赖（检索索引 data/index/ 已提交，无需构建）
python -m venv .venv && .venv/bin/pip install -r requirements.txt
(cd frontend && npm install)

# 后端（终端 1）。用这个入口，不要直接跑 uvicorn：它只监听本机，并关闭了可被伪造的代理头
PYTHONPATH=. .venv/bin/python -m src.api

# 前端（终端 2），打开 http://localhost:3000
cd frontend && npm run dev
```

后端不在 8000 端口时，用环境变量 `API_BASE` 告诉前端（生产构建时也要设置）。

测试：`for t in tests/test_*.py; do PYTHONPATH=. .venv/bin/python $t; done`

## 安全

- **限流**：问答接口按访客（每分钟 3 次、每天 30 次）和全站（每分钟 6 次、每天 200 次）限流，最多 3 个回答同时生成，可在 `.env` 调整。全站上限是兜底：即使有人伪造或轮换 IP，也只能用掉这么多 Gemini 额度。计数在内存里，后端重启后清零。
- **单次成本上限**：请求体最大 128KB，对话历史最多 24,000 字；单个问题最多约 5 次工具调用，模型 60 秒超时、输出最多 4096 token。
- **前端**：每个请求生成随机 nonce 的 CSP，禁止加载外部脚本和远程图片（防止模型输出被用来外传数据），并禁止被嵌入 iframe。
- **部署注意**：后端只应监听本机，由 Next.js 对外。若部署在会写入真实客户端 IP 的反向代理后面，把 `TRUSTED_PROXY_HOPS` 设为 1，否则所有访客共用一个限流额度。目前没有登录；要限制访问人群，需要在前面再加一层认证。
- **检索索引**：重新抽取数据后，在本地运行 `PYTHONPATH=. .venv/bin/python -m src.rag.ingest` 更新 `data/index/` 并提交（只为改动过的片段调用向量接口；免费层每分钟 100 条，脚本会自动等待）。

## 开发状态

M0-M5 已完成：技术选型、三家公司财报抽取与结构化、指标计算、风险信号识别（量化规则 + LLM语义扫描）、RAG 问答 chatbot + 会计准则讲解知识库、FastAPI 后端与 Next.js 前端（指标对比 / 风险信号 / 流式问答）。详见 `docs/DESIGN.md` 中的实施路线图（M0 ~ M6）。

## 目录结构

见 `docs/DESIGN.md` 第4节。
