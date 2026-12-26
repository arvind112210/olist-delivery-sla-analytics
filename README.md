# Olist E-Commerce Delivery SLA, Freight Economics & Review Impact Analytics

End-to-end operations and customer analytics across **99,441 real Brazilian e-commerce orders** (6 normalized tables from the Olist public dataset) using **MySQL 8.0**, **Python (Pandas, SciPy, Matplotlib)**, and a formatted **3-tab Excel Operations Workbook**.

## Business Problem

Marketplace growth stalls when late deliveries trigger 1-star ratings and suppress repeat purchases. This project diagnoses **where SLA breaches originate (Carrier Transit vs. Seller Handoff)**, quantifies the **exact delay threshold where customer satisfaction collapses**, evaluates **freight-to-price economics**, and segments customers by **RFM value** using `customer_unique_id`.

## Key Findings (96,470 Valid Delivered Orders)

| Metric | Result |
| :--- | :--- |
| Overall SLA Breach Rate | **8.11%** (7,826 late orders) |
| Delay Attribution Split | **72.8% Carrier Transit** (5,698) vs. **27.2% Seller Handoff** (2,128) |
| Avg Review Score (On-Time vs. Late) | **4.29** vs. **2.57** (Mann-Whitney U, $p < 0.001$) |
| 1-Star Review Rate (On-Time vs. Late) | **6.59%** vs. **46.22%** (**7.01x risk**, $\chi^2 = 12,564.84$, Cramér's $V = 0.3621$) |
| Day-3 Satisfaction Cliff | 1-star rate jumps from **13.77%** (1–3d late) to **53.02%** (4–7d late) and **69.61%** (15+d late) |
| First-Order SLA Impact on Repeat Rate | **3.05%** (On-Time) vs. **2.49%** (Late), $p = 0.0068$ |
| Highest-Risk States ($\ge 500$ orders) | **MA** (19.67% late, 38.30% median freight/price) & **RJ** (13.47% late across 12,350 orders) |
| Peak SLA Breach Months | **Mar 2018** (21.36%), **Feb 2018** (15.99%), **Nov 2017** (14.31%) |
| High-Value Concentration (RFM) | **At-Risk High-Value** buyers = **17.1%** of customers generating **42.2%** of GMV |

## Visual Highlights

| Delay Severity Review Cliff | SLA Attribution by State |
| :---: | :---: |
| ![Delay Cliff](visuals/01_delay_severity_review_cliff.png) | ![State SLA](visuals/02_sla_attribution_by_state.png) |

| Monthly Volume vs. SLA Breach | Category Freight Burden vs. Late Rate |
| :---: | :---: |
| ![Monthly Trend](visuals/03_monthly_sla_trend.png) | ![Category Freight](visuals/04_freight_ratio_by_category.png) |

## Data Hygiene & Modeling Safeguards

- **Prevented Join Fan-Out:** Aggregated `112,650` order items and deduplicated `547` multi-review orders to strict order grain (`99,441` rows) before joining.
- **Clean Denominators:** Isolated `96,470` valid delivered orders for SLA calculations and excluded unreviewed orders from review-rate denominators.
- **True Customer Identity:** Computed repeat-purchase rates and RFM segments on `customer_unique_id` (`96,096` unique people) rather than per-order `customer_id`.

## Project Structure

```text
olist-delivery-sla-analytics/
├── sql/
│   ├── 01_schema_views.sql          # MySQL 8.0 schema, CSV loader & clean delivered view
│   └── 02_kpi_analytics.sql         # CTEs & window functions (DENSE_RANK, LAG, ROW_NUMBER)
├── scripts/
│   ├── prepare_olist_data.py        # Order-grain cleaning, translation & delay attribution
│   ├── run_analysis.py              # Chi-Square, Mann-Whitney U, RFM & 4 visuals
│   └── build_excel_report.py        # 3-tab formatted Excel executive workbook
├── data/processed/                  # Summary CSVs & key_metrics.json
├── visuals/                         # 4 publication-ready PNG charts
├── Olist_SLA_Operations_Report.xlsx # Stakeholder operations report
├── requirements.txt
└── README.md
```

## How to Reproduce

1. Download the [Olist Brazilian E-Commerce Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) from Kaggle and place the 6 CSVs in `data/raw/`.
2. Install dependencies and run the pipeline:

```bash
pip install -r requirements.txt
python scripts/prepare_olist_data.py
python scripts/run_analysis.py
python scripts/build_excel_report.py
```

3. Optional: Load `data/processed/olist_orders_master.csv` into MySQL 8.0 using `sql/01_schema_views.sql` and run `sql/02_kpi_analytics.sql`.
