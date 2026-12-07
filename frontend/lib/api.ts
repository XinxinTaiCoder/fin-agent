export type Unit = "usd" | "percent" | "multiple";
export type Metric = { key: string; label: string; unit: Unit };
export type Profile = {
  id: string;
  name_zh: string;
  name_en: string;
  ticker: string;
  standard: string;
  currency: string;
  fiscal_year: number;
  report_type: string;
};
export type Company = Profile & { years: Record<string, Record<string, number | null>> };
export type Comparison = { metrics: Metric[]; companies: Company[] };

export type RiskReport = {
  quantitative_signals: {
    code: string;
    severity: string;
    description: string;
    fiscal_year: number;
    evidence: Record<string, number | null>;
  }[];
  auditor_opinion: {
    opinion_type: string;
    going_concern_doubt: boolean;
    material_weakness: boolean;
    key_audit_matters: string[];
    notable_disclosures: string[];
    summary: string;
  };
  narrative_signals: Record<
    string,
    {
      category: string;
      severity: string;
      description: string;
      evidence_quote: string;
      quote_verified?: boolean;
      numbers_verified?: boolean;
    }[]
  >;
};
export type CompanyRisk = {
  company: Profile;
  report: RiskReport | null;
  sections: Record<string, [number, number]>;
};

const API_BASE = process.env.API_BASE ?? "http://127.0.0.1:8000";

/** Server-side fetch, straight to the backend. */
export async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${path} returned ${res.status}`);
  return res.json();
}

export function formatValue(value: number | null | undefined, unit: Unit): string {
  if (value == null) return "未披露";
  if (unit === "usd") {
    const yi = value / 1e8;
    return `${yi < 0 ? "−" : ""}$${Math.abs(yi).toLocaleString("en-US", { maximumFractionDigits: 1 })}亿`;
  }
  if (unit === "percent") return `${(value * 100).toFixed(1)}%`.replace("-", "−");
  return `${value.toFixed(2)}×`.replace("-", "−");
}
