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
- **向量检索（RAG）**：Chroma（本地 ONNX embedding，零成本），问答 Agent 用 `langchain-google-genai`（原生 Gemini 工具调用，OpenAI 兼容层不支持多轮 tool call）

## 开发状态

M0-M4 已完成：技术选型、三家公司财报抽取与结构化、指标计算、风险信号识别（量化规则 + LLM语义扫描）、RAG 问答 chatbot + 会计准则讲解知识库。详见 `docs/DESIGN.md` 中的实施路线图（M0 ~ M6）。

## 目录结构

见 `docs/DESIGN.md` 第4节。
