import type { Metadata } from "next";
import { connection } from "next/server";
import type { ReactNode } from "react";
import Nav from "@/components/Nav";
import "./globals.css";

export const metadata: Metadata = {
  title: "Fin-Agent 财报分析",
  description: "特斯拉、小米、比亚迪 2025 年报的指标对比、风险信号与问答",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  // Render per request so every page gets the fresh CSP nonce from proxy.ts.
  await connection();
  return (
    <html lang="zh-CN">
      <body>
        <Nav />
        <main>{children}</main>
        <footer>仅用于财报信息整理与教育/研究目的，不构成任何投资建议。</footer>
      </body>
    </html>
  );
}
