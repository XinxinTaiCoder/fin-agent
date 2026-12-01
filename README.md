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

- **LLM**：通义千问 Qwen（主力，复杂推理/抽取） + 智谱 GLM-4-Flash via Z.ai（轻量任务，永久免费）— 均为 OpenAI 兼容接口，中国大陆/香港/美国均可直连
- **Agent 编排**：LangChain + LangGraph
- **后端**：FastAPI
- **前端**：Next.js
- **财报解析**：PyMuPDF / pdfplumber
- **向量检索（RAG）**：Chroma

## 开发状态

项目初始化中，详见 `docs/DESIGN.md` 中的实施路线图（M0 ~ M6）。

## 目录结构

见 `docs/DESIGN.md` 第4节。
