"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

type Message = { role: "user" | "assistant"; content: string; tools?: string[]; error?: string };
type StreamEvent =
  | { type: "token"; text: string }
  | { type: "tool"; name: string; args: Record<string, unknown> }
  | { type: "error"; message: string }
  | { type: "reset" }
  | { type: "done" };

const TOOL_LABELS: Record<string, string> = {
  get_metrics: "读取指标",
  get_risk_signals: "读取风险报告",
  search_financial_data: "检索年报",
  search_accounting_standards: "检索会计准则",
};
const COMPANY_NAMES: Record<string, string> = { tesla: "特斯拉", xiaomi: "小米", byd: "比亚迪", meituan: "美团" };
const EXAMPLES = [
  "美团2025年为什么由盈转亏？",
  "2025年哪家公司的毛利率最高？",
  "比亚迪有哪些财务风险？",
  "为什么比亚迪的利润表没有毛利润这一行？",
];
// Stay inside the API's limits (20 messages, 24,000 characters in total).
const MAX_HISTORY = 19;
const MAX_TOTAL_CHARS = 20_000;

/** Newest messages that fit the budget, oldest dropped first. */
function trimHistory(history: Message[]): { role: Message["role"]; content: string }[] {
  const kept: { role: Message["role"]; content: string }[] = [];
  let total = 0;
  for (const { role, content } of history.filter((m) => m.content && !m.error).reverse()) {
    if (kept.length === MAX_HISTORY || total + content.length > MAX_TOTAL_CHARS) break;
    kept.unshift({ role, content });
    total += content.length;
  }
  // A conversation must start with the user, or the model sees a dangling reply.
  while (kept.length > 1 && kept[0].role !== "user") kept.shift();
  return kept;
}

function toolLabel(name: string, args: Record<string, unknown>): string {
  const company = COMPANY_NAMES[String(args.company_id ?? "")];
  return (TOOL_LABELS[name] ?? name) + (company ? `·${company}` : "");
}

async function* readEvents(body: ReadableStream<Uint8Array<ArrayBuffer>>): AsyncGenerator<StreamEvent> {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const parts = buffer.split("\n\n");
    buffer = parts.pop()!;
    for (const part of parts) {
      if (part.startsWith("data: ")) yield JSON.parse(part.slice(6));
    }
  }
}

export default function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (messages.length) endRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  async function send(question: string) {
    if (!question.trim() || busy) return;
    const history = [...messages, { role: "user" as const, content: question.trim() }];
    setMessages([...history, { role: "assistant", content: "" }]);
    setInput("");
    setBusy(true);

    const patch = (update: (m: Message) => Message) =>
      setMessages((all) => [...all.slice(0, -1), update(all[all.length - 1])]);

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: trimHistory(history) }),
      });
      if (!res.ok || !res.body) {
        // 429 and 413 carry a message meant for the user.
        const detail = await res.json().then((d) => d.detail, () => null);
        patch((m) => ({ ...m, error: typeof detail === "string" ? detail : "请求失败，请重试。" }));
        return;
      }

      let finished = false;
      for await (const event of readEvents(res.body)) {
        if (event.type === "token") patch((m) => ({ ...m, content: m.content + event.text }));
        else if (event.type === "tool")
          patch((m) => ({ ...m, tools: [...(m.tools ?? []), toolLabel(event.name, event.args)] }));
        else if (event.type === "reset") patch((m) => ({ role: m.role, content: "" }));
        else {
          finished = true;
          if (event.type === "error") patch((m) => ({ ...m, error: event.message }));
        }
      }
      if (!finished) throw new Error("stream ended early");
    } catch {
      patch((m) => ({ ...m, error: "连接后端失败或回答中断，请重试。" }));
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    send(input);
  }

  return (
    <div className="chat">
      <h1>财报问答</h1>
      {messages.length === 0 && (
        <div className="examples">
          <p className="muted">可以问数据、风险或会计准则，例如：</p>
          {EXAMPLES.map((q) => (
            <button key={q} onClick={() => send(q)}>
              {q}
            </button>
          ))}
        </div>
      )}
      <div aria-live="polite" aria-busy={busy}>
        {messages.map((m, i) => (
          <div key={i} className={`message ${m.role}`}>
            {m.tools && <p className="tools">{[...new Set(m.tools)].join(" → ")}</p>}
            {m.role === "user" ? (
              m.content
            ) : (
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                disallowedElements={["img"]}
                components={{ a: (props) => <a {...props} target="_blank" rel="noopener noreferrer nofollow" /> }}
              >
                {m.content}
              </ReactMarkdown>
            )}
            {busy && i === messages.length - 1 && !m.content && <p className="muted">思考中…</p>}
            {m.error && <p className="error">⚠ {m.error}</p>}
          </div>
        ))}
      </div>
      <form onSubmit={onSubmit}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          maxLength={2000}
          placeholder="输入问题"
          aria-label="输入问题"
        />
        <button className="primary" disabled={busy || !input.trim()}>
          发送
        </button>
      </form>
      <div ref={endRef} />
    </div>
  );
}
