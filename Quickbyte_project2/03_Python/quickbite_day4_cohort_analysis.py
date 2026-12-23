from pathlib import Path
import hashlib
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "02_Cleaned_Data" / "QuickBite_Orders_Clean.csv"
OUT = ROOT / "02_Cleaned_Data"
CHARTS = ROOT / "06_Charts"
REPORTS = ROOT / "07_Reports"

CHARTS.mkdir(exist_ok=True)
REPORTS.mkdir(exist_ok=True)

sns.set_theme(style="whitegrid", palette="deep")

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

print("Loading cleaned orders...")
original_hash = sha256(INPUT)
df = pd.read_csv(INPUT)

required = {
    "order_id", "customer_id", "order_time", "status",
    "is_late", "coupon_code"
}
missing = required - set(df.columns)
if missing:
    raise ValueError(f"Missing required columns: {sorted(missing)}")

if df["order_id"].duplicated().any():
    raise ValueError("Duplicate order IDs found.")

df["order_time"] = pd.to_datetime(df["order_time"], errors="coerce")
df["is_late"] = pd.to_numeric(df["is_late"], errors="coerce")

# Only valid Delivered orders participate in customer cohorts.
delivered = df[
    (df["status"] == "Delivered") &
    df["customer_id"].notna() &
    df["order_time"].notna()
].copy()

if delivered.empty:
    raise ValueError("No valid Delivered orders available.")

delivered["order_month"] = delivered["order_time"].dt.to_period("M")

# Chronologically identify each customer's first Delivered order.
delivered = delivered.sort_values(
    ["customer_id", "order_time", "order_id"]
).copy()

first_orders = delivered.drop_duplicates(
    subset="customer_id", keep="first"
).copy()

first_orders = first_orders.rename(columns={
    "order_id": "first_order_id",
    "order_time": "first_order_time",
    "order_month": "cohort_month",
    "is_late": "first_order_is_late",
    "coupon_code": "first_order_coupon"
})

first_orders["cohort_month"] = first_orders["cohort_month"].astype(str)

first_lookup = first_orders[
    ["customer_id", "first_order_time", "cohort_month",
     "first_order_is_late", "first_order_coupon"]
].copy()

# Assign every delivered order to its customer's first-order cohort.
analysis = delivered.merge(
    first_lookup,
    on="customer_id",
    how="left",
    validate="many_to_one"
)

analysis["activity_month"] = analysis["order_time"].dt.to_period("M")
analysis["cohort_period"] = pd.PeriodIndex(
    analysis["cohort_month"], freq="M"
)
analysis["month_number"] = (
    (analysis["activity_month"].dt.year -
     analysis["cohort_period"].dt.year) * 12
    + analysis["activity_month"].dt.month
    - analysis["cohort_period"].dt.month
)

if (analysis["month_number"] < 0).any():
    raise AssertionError("Found activity before cohort month.")

# Retention: distinct active customers / distinct Month 0 cohort customers.
cohort_sizes = first_orders.groupby("cohort_month")[
    "customer_id"
].nunique()

active = analysis.groupby(
    ["cohort_month", "month_number"]
)["customer_id"].nunique()

latest_month = delivered["order_month"].max()
cohort_periods = sorted(first_orders["cohort_month"].unique())

retention_rows = []
for cohort in cohort_periods:
    cohort_period = pd.Period(cohort, freq="M")
    size = int(cohort_sizes.loc[cohort])
    max_age = (
        (latest_month.year - cohort_period.year) * 12
        + latest_month.month - cohort_period.month
    )

    for age in range(max_age + 1):
        count = int(active.get((cohort, age), 0))
        retention_rows.append({
            "cohort_month": cohort,
            "month_number": age,
            "cohort_customers": size,
            "active_customers": count,
            "retention_rate": count / size if size else np.nan
        })

retention = pd.DataFrame(retention_rows)

retention_matrix = retention.pivot(
    index="cohort_month",
    columns="month_number",
    values="retention_rate"
)

retention.to_csv(
    OUT / "QuickBite_Cohort_Retention.csv",
    index=False
)
retention_matrix.to_csv(
    OUT / "QuickBite_Cohort_Retention_Matrix.csv"
)

# Repeat purchase: at least one strictly later Delivered order.
later_orders = analysis[
    analysis["order_time"] > analysis["first_order_time"]
].groupby("customer_id").size()

first_orders["repeat_purchase"] = (
    first_orders["customer_id"].isin(later_orders.index)
).astype(int)

# First-order lateness comparison: exclude unknown first-order lateness.
late_groups = first_orders[
    first_orders["first_order_is_late"].isin([0, 1])
].copy()

late_groups["first_order_type"] = late_groups[
    "first_order_is_late"
].map({0: "On-time first order", 1: "Late first order"})

lateness_summary = late_groups.groupby("first_order_type").agg(
    customers=("customer_id", "nunique"),
    repeat_customers=("repeat_purchase", "sum"),
    repeat_rate=("repeat_purchase", "mean")
).reset_index()

lateness_summary.to_csv(
    OUT / "QuickBite_Repeat_Rate_First_Order_Lateness.csv",
    index=False
)

# QUICK50 comparison based on first Delivered order coupon.
first_orders["coupon_group"] = np.where(
    first_orders["first_order_coupon"].fillna("").astype(str)
    .str.strip().str.upper().eq("QUICK50"),
    "QUICK50",
    "No QUICK50"
)

coupon_summary = first_orders.groupby("coupon_group").agg(
    customers=("customer_id", "nunique"),
    repeat_customers=("repeat_purchase", "sum"),
    repeat_rate=("repeat_purchase", "mean")
).reset_index()

coupon_summary.to_csv(
    OUT / "QuickBite_Repeat_Rate_QUICK50.csv",
    index=False
)

# Full customer-level first order and repeat status.
first_orders[[
    "customer_id", "first_order_id", "first_order_time",
    "cohort_month", "first_order_is_late",
    "first_order_coupon", "coupon_group", "repeat_purchase"
]].to_csv(
    OUT / "QuickBite_Customer_First_Order_Summary.csv",
    index=False
)

# Chart 1: Cohort retention heatmap.
fig, ax = plt.subplots(
    figsize=(max(10, len(retention_matrix.columns) * 1.1),
             max(5, len(retention_matrix.index) * 0.55))
)
sns.heatmap(
    retention_matrix * 100,
    annot=True,
    fmt=".1f",
    cmap="Blues",
    vmin=0,
    vmax=100,
    mask=retention_matrix.isna(),
    linewidths=0.4,
    cbar_kws={"label": "Customer retention (%)"},
    ax=ax
)
ax.set_title("QuickBite Customer Cohort Retention")
ax.set_xlabel("Months since first Delivered order")
ax.set_ylabel("Cohort month")
fig.tight_layout()
fig.savefig(CHARTS / "day4_cohort_retention_heatmap.png", dpi=160)
plt.close(fig)

# Chart 2: Repeat purchase by first-order lateness.
fig, ax = plt.subplots(figsize=(9, 6))
if not lateness_summary.empty:
    plot = lateness_summary.copy()
    plot["repeat_percentage"] = plot["repeat_rate"] * 100
    sns.barplot(
        data=plot, x="first_order_type",
        y="repeat_percentage", ax=ax
    )
    for i, row in plot.reset_index(drop=True).iterrows():
        ax.text(
            i, row["repeat_percentage"],
            f"n={int(row['customers'])}",
            ha="center", va="bottom"
        )
ax.set_title("Repeat Purchase by First-Order Delivery Performance")
ax.set_xlabel("First Delivered order")
ax.set_ylabel("Customers who placed a later Delivered order (%)")
fig.tight_layout()
fig.savefig(CHARTS / "day4_repeat_by_first_order_lateness.png", dpi=160)
plt.close(fig)

# Chart 3: Repeat purchase by QUICK50.
fig, ax = plt.subplots(figsize=(9, 6))
if not coupon_summary.empty:
    plot = coupon_summary.copy()
    plot["repeat_percentage"] = plot["repeat_rate"] * 100
    sns.barplot(
        data=plot, x="coupon_group",
        y="repeat_percentage", ax=ax
    )
    for i, row in plot.reset_index(drop=True).iterrows():
        ax.text(
            i, row["repeat_percentage"],
            f"n={int(row['customers'])}",
            ha="center", va="bottom"
        )
ax.set_title("Repeat Purchase: QUICK50 vs No QUICK50")
ax.set_xlabel("Coupon on first Delivered order")
ax.set_ylabel("Customers who placed a later Delivered order (%)")
fig.tight_layout()
fig.savefig(CHARTS / "day4_repeat_by_quick50.png", dpi=160)
plt.close(fig)

# Quality and integrity checks.
if len(df) != len(pd.read_csv(INPUT)):
    raise AssertionError("Input row count changed.")
if sha256(INPUT) != original_hash:
    raise AssertionError("Cleaned source CSV was modified.")
if first_orders["customer_id"].duplicated().any():
    raise AssertionError("More than one first order per customer.")
if not retention_matrix.iloc[:, 0].dropna().eq(1.0).all():
    raise AssertionError("Month 0 retention must equal 100%.")
# Every observed cohort-month must have a valid retention rate.
if retention["retention_rate"].isna().any():
    raise AssertionError("Missing retention rate in an observed cohort-month.")

# NA cells in the pivoted matrix represent future, unobserved months.
# They must remain NA rather than being incorrectly converted to zero.
for cohort in cohort_periods:
    cohort_period = pd.Period(cohort, freq="M")
    max_age = (
        (latest_month.year - cohort_period.year) * 12
        + latest_month.month - cohort_period.month
    )

    observed = retention_matrix.loc[cohort].iloc[:max_age + 1]
    future = retention_matrix.loc[cohort].iloc[max_age + 1:]

    if observed.isna().any():
        raise AssertionError(
            f"Missing retention data in observed months for {cohort}."
        )

    if future.notna().any():
        raise AssertionError(
            f"Unexpected data in future months for {cohort}."
        )

chart_names = [
    "day4_cohort_retention_heatmap.png",
    "day4_repeat_by_first_order_lateness.png",
    "day4_repeat_by_quick50.png"
]
for name in chart_names:
    path = CHARTS / name
    if not path.exists() or path.stat().st_size == 0:
        raise AssertionError(f"Missing or empty chart: {name}")

# Generate report.
report = [
    "QUICKBITE — DAY 4 CUSTOMER COHORT ANALYSIS",
    "=" * 52,
    f"Input orders: {len(df):,}",
    f"Delivered orders used: {len(delivered):,}",
    f"Unique customers with Delivered orders: {len(first_orders):,}",
    f"First Delivered orders identified: {len(first_orders):,}",
    f"First Delivered order cohort range: {cohort_periods[0]} to {latest_month}",
    "",
    "COHORT RETENTION MATRIX (PERCENTAGE)",
    (retention_matrix * 100).round(2).to_string(),
    "",
    "REPEAT PURCHASE BY FIRST-ORDER LATENESS",
    lateness_summary.to_string(index=False),
    "",
    "REPEAT PURCHASE BY QUICK50",
    coupon_summary.to_string(index=False),
    "",
    "INTERPRETATION NOTES",
    "- Repeat purchase means at least one strictly later Delivered order.",
    "- First-order lateness comparison excludes unknown first-order lateness.",
    "- QUICK50 classification uses the first Delivered order's coupon.",
    "- Cohort retention uses distinct customers and Month 0 cohort size.",
    "- Only elapsed calendar months through the latest Delivered month are included.",
    "- Results describe associations and do not establish causation.",
    "- Customers with no subsequent Delivered order are non-repeat customers.",
    "",
    "VALIDATION",
    "- One first Delivered order per customer: PASS.",
    "- Month 0 retention equals 100%: PASS.",
    "- Future unobserved months excluded: PASS.",
    "- Cleaned source CSV unchanged: PASS.",
    "- Three chart files generated: PASS."
]

report_path = REPORTS / "QuickBite_Day4_Cohort_Report.txt"
report_path.write_text("\n".join(report), encoding="utf-8")

# Create a reproducible Jupyter notebook that executes this script.
import nbformat
notebook = nbformat.v4.new_notebook()
notebook["metadata"] = {
    "kernelspec": {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3"
    }
}
notebook.cells = [
    nbformat.v4.new_markdown_cell(
        "# QuickBite — Day 4 Customer Cohort Analysis\n"
        "This notebook executes the reproducible Day 4 analysis script. "
        "It calculates first-delivery cohorts, monthly retention, repeat "
        "purchase by first-order lateness, and QUICK50 comparisons."
    ),
    nbformat.v4.new_code_cell(
        "from pathlib import Path\n"
        "script = Path('03_Python/quickbite_day4_cohort_analysis.py')\n"
        "exec(compile(script.read_text(encoding='utf-8'), str(script), 'exec'))"
    )
]
nbformat.write(
    notebook,
    ROOT / "03_Python" / "QuickBite_Customer_Cohorts.ipynb"
)

print("\nDAY 4 ANALYSIS COMPLETED")
print("Delivered orders:", f"{len(delivered):,}")
print("Unique customers:", f"{len(first_orders):,}")
print("Cohort months:", len(cohort_periods))
print("\nRepeat purchase by first-order lateness:")
print(lateness_summary.to_string(index=False))
print("\nRepeat purchase by QUICK50:")
print(coupon_summary.to_string(index=False))
print("\nRetention matrix:")
print((retention_matrix * 100).round(2).to_string())
print("\nAll Day 4 validation checks passed.")
