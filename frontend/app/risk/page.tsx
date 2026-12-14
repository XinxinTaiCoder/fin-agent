import { formatValue, getJson, type CompanyRisk } from "@/lib/api";

export const dynamic = "force-dynamic";

const SEVERITY: Record<string, { icon: string; label: string; rank: number }> = {
  high: { icon: "▲", label: "高", rank: 0 },
  medium: { icon: "◆", label: "中", rank: 1 },
  low: { icon: "●", label: "低", rank: 2 },
};
const OPINION: Record<string, string> = {
  unqualified: "无保留意见",
  qualified: "保留意见",
  adverse: "否定意见",
  disclaimer: "无法表示意见",
};
const EVIDENCE: Record<string, { label: string; unit: "percent" | "multiple" }> = {
  current_ratio: { label: "流动比率", unit: "multiple" },
  quick_ratio: { label: "速动比率", unit: "multiple" },
  debt_to_assets: { label: "资产负债率", unit: "percent" },
  cfo_to_net_income: { label: "经营现金流/净利润", unit: "multiple" },
  revenue_yoy_growth: { label: "营收同比", unit: "percent" },
  net_income_yoy_growth: { label: "净利润同比", unit: "percent" },
  gross_margin_delta: { label: "毛利率变动", unit: "percent" },
  prior: { label: "上年", unit: "percent" },
  current: { label: "本年", unit: "percent" },
};

const SECTION_LABELS: Record<string, string> = {
  risk_factors: "风险因素（Item 1A）",
  financial_risk_note: "附注·金融风险管理",
  financial_review: "管理层讨论与分析·财务回顾",
  mdna: "管理层讨论与分析",
  auditor_report: "审计报告",
};

function sectionSource(section: string, pages?: [number, number]): string {
  const label = SECTION_LABELS[section] ?? section;
  return pages ? `${label}，年报第 ${pages[0]}–${pages[1]} 页` : label;
}

const rank = (s: { severity: string }) => SEVERITY[s.severity]?.rank ?? 3;

function Severity({ level }: { level: string }) {
  const s = SEVERITY[level];
  return (
    <span className={`severity ${level}`}>
      <i aria-hidden>{s?.icon ?? "●"}</i> {s?.label ?? level}
    </span>
  );
}

function evidenceText(evidence: Record<string, number | null>): string {
  // free_cash_flow is in the filer's native units; the dashboard shows it in USD.
  return Object.entries(evidence)
    .filter(([key]) => key in EVIDENCE)
    .map(([key, v]) => `${EVIDENCE[key].label} ${formatValue(v, EVIDENCE[key].unit)}`)
    .join("，");
}

export default async function RiskPage() {
  const risks = await getJson<CompanyRisk[]>("/api/risks");
  return (
    <>
      <h1>风险信号</h1>
      <p className="muted">量化信号由固定规则计算；语义信号由模型从年报原文识别，附原文引文和页码，引文会自动与原文逐字比对，请以原文为准。</p>
      <div className="risk-grid">
        {risks.map(({ company, report, sections }) => (
          <section className="card" key={company.id}>
            <h2>
              <span className="dot" style={{ background: `var(--${company.id})` }} />
              {company.name_zh} <small>{company.ticker}</small>
            </h2>
            {!report ? (
              <p className="muted">尚未生成风险报告。</p>
            ) : (
              <>
                <h3>审计意见</h3>
                <p>
                  {OPINION[report.auditor_opinion.opinion_type] ?? report.auditor_opinion.opinion_type}
                  {report.auditor_opinion.going_concern_doubt && "，持续经营存疑"}
                  {report.auditor_opinion.material_weakness && "，内控存在重大缺陷"}
                </p>
                <p className="muted">关键审计事项：{report.auditor_opinion.key_audit_matters.join("；") || "无"}</p>
                <p className="muted">来源：{sectionSource("auditor_report", sections.auditor_report)}</p>

                <h3>量化信号</h3>
                {report.quantitative_signals.length === 0 && <p className="muted">未触发任何规则。</p>}
                <ul>
                  {[...report.quantitative_signals]
                    .sort((a, b) => b.fiscal_year - a.fiscal_year || rank(a) - rank(b))
                    .map((s) => (
                      <li key={`${s.fiscal_year}-${s.code}`}>
                        <Severity level={s.severity} /> FY{s.fiscal_year} {s.description}
                        <div className="muted">{evidenceText(s.evidence)}</div>
                      </li>
                    ))}
                </ul>

                <h3>语义信号</h3>
                {Object.keys(report.narrative_signals).length === 0 && (
                  <p className="muted">未做语义扫描。</p>
                )}
                <ul>
                  {Object.entries(report.narrative_signals)
                    .flatMap(([section, signals]) => signals.map((s) => ({ ...s, section })))
                    .sort((a, b) => rank(a) - rank(b))
                    .map((s, i) => (
                      <li key={i}>
                        <Severity level={s.severity} /> {s.description}
                        <details>
                          <summary>
                            原文依据
                            {(s.quote_verified === false || s.numbers_verified === false) && (
                              <span className="unverified">
                                （
                                {[
                                  s.quote_verified === false && "引文未能在原文中逐字核实",
                                  s.numbers_verified === false && "描述中有数字未在原文中找到",
                                ]
                                  .filter(Boolean)
                                  .join("；")}
                                ）
                              </span>
                            )}
                          </summary>
                          <blockquote>{s.evidence_quote}</blockquote>
                          <p className="muted">{sectionSource(s.section, sections[s.section])}</p>
                        </details>
                      </li>
                    ))}
                </ul>
              </>
            )}
          </section>
        ))}
      </div>
    </>
  );
}
