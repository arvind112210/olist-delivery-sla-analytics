import json
import os
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

PROC_DIR = os.path.join("data", "processed")
OUT_FILE = "Olist_SLA_Operations_Report.xlsx"

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
SUBHEADER_FILL = PatternFill("solid", fgColor="D9E1F2")
HIGH_FILL = PatternFill("solid", fgColor="FCE4D6")
HEADER_FONT = Font(color="FFFFFF", bold=True)
BOLD_FONT = Font(bold=True)


def style_table(ws, start_row: int, df: pd.DataFrame, pct_cols=None, money_cols=None, dec_cols=None):
    pct_cols = set(pct_cols or [])
    money_cols = set(money_cols or [])
    dec_cols = set(dec_cols or [])

    for c_idx, col_name in enumerate(df.columns, 1):
        cell = ws.cell(row=start_row, column=c_idx, value=col_name.replace("_", " ").title())
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for r_offset, row in enumerate(df.itertuples(index=False), 1):
        r_num = start_row + r_offset
        for c_idx, (col_name, val) in enumerate(zip(df.columns, row), 1):
            cell = ws.cell(row=r_num, column=c_idx, value=val)
            if col_name in pct_cols and isinstance(val, (int, float)):
                cell.value = val / 100.0
                cell.number_format = "0.00%"
            elif col_name in money_cols and isinstance(val, (int, float)):
                cell.number_format = "#,##0.00"
            elif col_name in dec_cols and isinstance(val, (int, float)):
                cell.number_format = "0.00"
            elif isinstance(val, int):
                cell.number_format = "#,##0"


def autofit(ws):
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col_letter].width = min(max_len + 4, 34)


def main():
    with open(os.path.join(PROC_DIR, "key_metrics.json"), encoding="utf-8") as f:
        m = json.load(f)

    cliff = pd.read_csv(os.path.join(PROC_DIR, "delay_cliff_summary.csv"))
    states = pd.read_csv(os.path.join(PROC_DIR, "state_sla_summary.csv"))
    cats = pd.read_csv(os.path.join(PROC_DIR, "category_sla_summary.csv"))
    rfm = pd.read_csv(os.path.join(PROC_DIR, "rfm_summary.csv"))

    wb = Workbook()

    # Tab 1: Executive Summary
    ws1 = wb.active
    ws1.title = "Executive_Summary"
    ws1["A1"] = "Olist E-Commerce Delivery SLA & Freight Analytics — Executive Summary"
    ws1["A1"].font = Font(size=13, bold=True, color="1F4E78")

    kpi_rows = [
        ("Valid Delivered Orders", f"{m['valid_delivered_orders']:,}"),
        ("Unique Delivered Customers", f"{m['unique_delivered_customers']:,}"),
        ("Total Delivered GMV (BRL)", f"{m['total_gmv_brl']:,.2f}"),
        ("Overall SLA Breach Rate", f"{m['overall_late_rate_pct']:.2f}%"),
        ("Breach Split (Carrier vs Seller)", f"{m['carrier_share_of_late_pct']:.1f}% Carrier / {m['seller_share_of_late_pct']:.1f}% Seller"),
        ("Review Score (On-Time vs Late)", f"{m['ontime_avg_review']:.2f} vs {m['late_avg_review']:.2f}"),
        ("1-Star Rate (On-Time vs Late)", f"{m['ontime_one_star_pct']:.2f}% vs {m['late_one_star_pct']:.2f}% ({m['one_star_risk_multiplier']}x risk)"),
        ("Chi-Square (Late vs 1-Star)", f"chi2 = {m['chi2_late_1star']:,.2f}, p < 0.001, Cramers V = {m['cramers_v_late_1star']}"),
        ("Repeat Rate (1st On-Time vs Late)", f"{m['first_order_ontime_repeat_pct']:.2f}% vs {m['first_order_late_repeat_pct']:.2f}% (p = {m['p_first_order_repeat']})"),
    ]
    ws1["A3"], ws1["B3"] = "KPI", "Value"
    for c in (ws1["A3"], ws1["B3"]):
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
    for i, (k, v) in enumerate(kpi_rows, 4):
        ws1.cell(row=i, column=1, value=k).font = BOLD_FONT
        ws1.cell(row=i, column=2, value=v)

    ws1["A15"] = "Delivery Delay Severity Cliff (Reviewed Orders)"
    ws1["A15"].font = Font(size=11, bold=True, color="1F4E78")
    style_table(ws1, 16, cliff, pct_cols=["one_star_pct"], dec_cols=["avg_review"])

    rfm_start = 16 + len(cliff) + 3
    ws1.cell(row=rfm_start - 1, column=1, value="RFM Customer Segments (customer_unique_id)").font = Font(size=11, bold=True, color="1F4E78")
    style_table(
        ws1,
        rfm_start,
        rfm[["segment", "customers", "customer_share_pct", "total_gmv_brl", "gmv_share_pct", "avg_monetary_brl", "ever_late_pct"]],
        pct_cols=["customer_share_pct", "gmv_share_pct", "ever_late_pct"],
        money_cols=["total_gmv_brl", "avg_monetary_brl"],
    )
    autofit(ws1)

    # Tab 2: State SLA Risk
    ws2 = wb.create_sheet("State_SLA_Risk")
    states["priority_tier"] = states.apply(
        lambda r: "P1 - Critical" if (r["late_rate_pct"] >= 12.0 or (r["delivered_orders"] >= 5000 and r["late_rate_pct"] >= 10.0))
        else ("P2 - Watch" if r["late_rate_pct"] >= 8.5 else "P3 - Stable"),
        axis=1,
    )
    style_table(
        ws2,
        1,
        states,
        pct_cols=["late_rate_pct", "carrier_late_pct", "seller_late_pct", "median_freight_ratio_pct"],
        money_cols=["gmv_brl"],
        dec_cols=["median_delivery_days", "avg_review"],
    )
    for r in range(2, len(states) + 2):
        if ws2.cell(row=r, column=len(states.columns)).value == "P1 - Critical":
            for c in range(1, len(states.columns) + 1):
                ws2.cell(row=r, column=c).fill = HIGH_FILL
    ws2.freeze_panes = "A2"
    autofit(ws2)

    # Tab 3: Category Freight & SLA
    ws3 = wb.create_sheet("Category_Freight_SLA")
    style_table(
        ws3,
        1,
        cats,
        pct_cols=["late_rate_pct", "median_freight_ratio_pct", "one_star_pct"],
        money_cols=["gmv_brl"],
        dec_cols=["avg_review"],
    )
    ws3.freeze_panes = "A2"
    autofit(ws3)

    wb.save(OUT_FILE)
    print(f"Saved formatted workbook: {OUT_FILE}")


if __name__ == "__main__":
    main()
