"use client";

import { useState } from "react";
import { formatValue, type Company, type Comparison, type Metric } from "@/lib/api";

const CHARTED = [
  "revenue",
  "net_income",
  "free_cash_flow",
  "gross_margin",
  "rd_intensity",
  "debt_to_assets",
];

function BarCard({ metric, companies, year }: { metric: Metric; companies: Company[]; year: string }) {
  const values = companies.map((c) => c.years[year]?.[metric.key] ?? null);
  const max = Math.max(0, ...values.map((v) => v ?? 0));
  const min = Math.min(0, ...values.map((v) => v ?? 0));
  const span = max - min || 1;
  const zero = (-min / span) * 100;

  return (
    <section className="card">
      <h2>{metric.label}</h2>
      {companies.map((c, i) => {
        const value = values[i];
        const width = (Math.abs(value ?? 0) / span) * 100;
        const negative = (value ?? 0) < 0;
        const prev = c.years[String(Number(year) - 1)]?.[metric.key];
        return (
          <div className="bar-row" key={c.id} tabIndex={0}>
            <span className="bar-name">{c.name_zh}</span>
            <span className="bar-track">
              <span className="bar-zero" style={{ left: `${zero}%` }} />
              {value != null && (
                <span
                  className={`bar ${negative ? "negative" : ""}`}
                  style={{
                    left: `${negative ? zero - width : zero}%`,
                    width: `${width}%`,
                    background: `var(--${c.id})`,
                  }}
                />
              )}
            </span>
            <span className="bar-value">{formatValue(value, metric.unit)}</span>
            <span className="tooltip" role="tooltip">
              {c.name_zh} FY{year}：{formatValue(value, metric.unit)}
              <br />
              FY{Number(year) - 1}：{prev === undefined ? "无数据" : formatValue(prev, metric.unit)}
            </span>
          </div>
        );
      })}
    </section>
  );
}

export default function Dashboard({ data }: { data: Comparison }) {
  const { companies, metrics } = data;
  // Only years every company reports can be compared.
  const years = Object.keys(companies[0].years)
    .filter((y) => companies.every((c) => y in c.years))
    .sort()
    .reverse();
  const [year, setYear] = useState(years[0]);

  return (
    <>
      <div className="title-row">
        <div>
          <h1>三家公司指标对比</h1>
          <p className="muted">金额按年均汇率（资产负债表用期末汇率）折算为美元；同比按原币种计算。</p>
        </div>
        <div className="segmented" role="group" aria-label="财年">
          {years.map((y) => (
            <button key={y} aria-pressed={y === year} onClick={() => setYear(y)}>
              FY{y}
            </button>
          ))}
        </div>
      </div>

      <div className="grid">
        {CHARTED.map((key) => (
          <BarCard key={key} metric={metrics.find((m) => m.key === key)!} companies={companies} year={year} />
        ))}
      </div>

      <section className="card table-card">
        <h2>全部指标（FY{year}）</h2>
        <table>
          <thead>
            <tr>
              <th scope="col">指标</th>
              {companies.map((c) => (
                <th scope="col" key={c.id}>
                  <span className="dot" style={{ background: `var(--${c.id})` }} />
                  {c.name_zh}
                  <small>{c.standard}</small>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {metrics.map((m) => (
              <tr key={m.key}>
                <th scope="row">{m.label}</th>
                {companies.map((c) => (
                  <td key={c.id}>{formatValue(c.years[year][m.key], m.unit)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted">小米的资产负债表未列示流动资产/流动负债小计，因此没有流动比率和速动比率。</p>
      </section>
    </>
  );
}
