"""Write the data files behind the Meituan demo page: python scripts/build_demo_data.py OUT_DIR

Every figure comes from the same pipeline the app uses (structured statements
-> src.metrics / data/interim risk reports); nothing is typed in by hand.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestion.loader import PROJECT_ROOT, get_company, load_companies
from src.metrics.aggregate import load_company_facts_by_fiscal_year
from src.metrics.overview import company_metrics

SCRIPT = Path(__file__).read_text(encoding="utf-8")
CODE_META = [{"label": "build_demo_data.py", "value": SCRIPT, "type": "code", "lang": "python"}]


def yi(value):  # RMB'000 -> 亿元
    return None if value is None else round(value * 1000 / 1e8, 1)


def r(value, digits=4):
    return None if value is None else round(value, digits)


def meituan_years():
    facts = load_company_facts_by_fiscal_year("meituan")
    metrics = company_metrics("meituan")
    rows = []
    for year in sorted(facts):
        f, m = facts[year], metrics[year]
        revenue = f["revenue"]
        rows.append({
            "fiscal_year": year,
            "revenue_rmb_yi": yi(revenue),
            "gross_profit_rmb_yi": yi(f.get("gross_profit")),
            "selling_expense_rmb_yi": yi(f.get("selling_expense")),
            "rd_expense_rmb_yi": yi(f.get("rd_expense")),
            "operating_income_rmb_yi": yi(f.get("operating_income")),
            "net_income_parent_rmb_yi": yi(f.get("net_income_attributable_to_parent")),
            "cfo_rmb_yi": yi(f.get("cfo")),
            "capex_rmb_yi": yi(f.get("capex")),
            "cash_and_equivalents_rmb_yi": yi(f.get("cash_and_equivalents")),
            "revenue_growth": r(m["revenue_growth"]),
            "gross_margin": r(m["gross_margin"]),
            "operating_margin": r(m["operating_margin"]),
            "net_margin": r(m["net_margin"]),
            "selling_expense_ratio": r(f["selling_expense"] / revenue),
            "rd_intensity": r(m["rd_intensity"]),
            "roe": r(m["roe"]),
            "debt_to_assets": r(m["debt_to_assets"]),
            "current_ratio": r(m["current_ratio"], 2),
            "source_filing": "FY2025 年报" if year >= 2024 else "FY2024 年报（比较期）",
        })
    return rows


def peers_2025():
    rows = []
    for cid in load_companies():
        company, m = get_company(cid), company_metrics(cid)[2025]
        rows.append({
            "company": company["name_zh"],
            "standard": company["standard"],
            "revenue_usd_yi": r(m["revenue"] / 1e8, 1),
            "net_income_usd_yi": r(m["net_income"] / 1e8, 1),
            "gross_margin": r(m["gross_margin"]),
            "net_margin": r(m["net_margin"]),
            "revenue_growth": r(m["revenue_growth"]),
            "debt_to_assets": r(m["debt_to_assets"]),
        })
    return rows


SECTION = {"mdna": "管理层讨论与分析", "financial_risk_note": "附注·金融风险管理"}
SEVERITY = {"high": "高", "medium": "中", "low": "低"}


def meituan_risks():
    report = json.loads((PROJECT_ROOT / "data/interim/meituan/risk_report.json").read_text(encoding="utf-8"))
    rows = []
    for s in report["quantitative_signals"]:
        rows.append({"id": f"q-{s['fiscal_year']}-{s['code']}", "kind": "量化规则", "section": f"FY{s['fiscal_year']} 指标",
                     "severity": SEVERITY[s["severity"]], "description": s["description"], "verification": "程序计算"})
    for section, signals in report["narrative_signals"].items():
        for i, s in enumerate(signals):
            verified = s.get("quote_verified") and s.get("numbers_verified")
            rows.append({"id": f"n-{section}-{i}", "kind": "语义扫描", "section": SECTION.get(section, section),
                         "severity": SEVERITY[s["severity"]], "description": s["description"],
                         "verification": "引文与数字均已核对" if verified else
                         ("数字已核对，引文非逐字" if s.get("numbers_verified") else "未通过核对")})
    opinion = report["auditor_opinion"]
    return rows, opinion


def write(out_dir: Path, name: str, rows, inputs: str):
    payload = {"rows": rows, "meta": CODE_META + [{"label": "Input", "value": inputs}]}
    (out_dir / name).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    write(out, "meituan_years.json", meituan_years(),
          "data/interim/meituan/*_structured.json（美团 FY2025 与 FY2024 港股年报，HKEXnews 03690）")
    write(out, "peers_2025.json", peers_2025(), "data/interim/*/*_structured.json + configs/fx_rates.yaml")
    risks, opinion = meituan_risks()
    write(out, "meituan_risks.json", risks, "data/interim/meituan/risk_report.json")
    write(out, "meituan_audit.json", [{
        "opinion": "无保留意见" if opinion["opinion_type"] == "unqualified" else opinion["opinion_type"],
        "going_concern_doubt": "否" if not opinion["going_concern_doubt"] else "是",
        "material_weakness": "否" if not opinion["material_weakness"] else "是",
        "key_audit_matters": "；".join(opinion["key_audit_matters"]),
    }], "data/interim/meituan/risk_report.json")
    print("wrote", sorted(p.name for p in out.glob("*.json")))
