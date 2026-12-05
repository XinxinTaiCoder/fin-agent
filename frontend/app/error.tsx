"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <div className="card">
      <h1>数据加载失败</h1>
      <p className="muted">请确认后端已启动：uvicorn src.api.main:app --port 8000</p>
      <button onClick={reset}>重试</button>
    </div>
  );
}
