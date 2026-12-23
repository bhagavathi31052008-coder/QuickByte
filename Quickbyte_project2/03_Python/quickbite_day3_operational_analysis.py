from pathlib import Path
import hashlib
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

ROOT = Path(__file__).resolve().parent.parent
ORDERS_FILE = ROOT / "02_Cleaned_Data" / "QuickBite_Orders_Clean.csv"
RESTAURANTS_FILE = ROOT / "01_Raw_Data" / "p2_restaurants.csv"
RIDERS_FILE = ROOT / "01_Raw_Data" / "p2_riders.csv"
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

print("Loading QuickBite datasets...")
source_hash = sha256(ORDERS_FILE)

orders = pd.read_csv(ORDERS_FILE)
restaurants = pd.read_csv(RESTAURANTS_FILE)
riders = pd.read_csv(RIDERS_FILE)

original_rows = len(orders)

required_order_columns = {
    "order_id", "restaurant_id", "rider_id", "order_hour",
    "promised_minutes", "delivery_minutes", "is_late",
    "status", "cancel_reason", "rating"
}
missing = required_order_columns - set(orders.columns)
if missing:
    raise ValueError(f"Missing required order columns: {sorted(missing)}")

if restaurants["restaurant_id"].duplicated().any():
    raise ValueError("Duplicate restaurant_id values found.")
if riders["rider_id"].duplicated().any():
    raise ValueError("Duplicate rider_id values found.")
if orders["order_id"].duplicated().any():
    raise ValueError("Duplicate order_id values found.")

# Convert analytical fields safely.
for col in ["delivery_minutes", "promised_minutes", "is_late",
            "rating", "order_hour"]:
    orders[col] = pd.to_numeric(orders[col], errors="coerce")

# Keep only the lookup columns needed for analysis.
restaurant_lookup = restaurants[["restaurant_id", "city"]].copy()
rider_lookup = riders[["rider_id", "vehicle_type"]].copy()

data = orders.merge(
    restaurant_lookup,
    on="restaurant_id",
    how="left",
    validate="many_to_one"
)

data = data.merge(
    rider_lookup,
    on="rider_id",
    how="left",
    validate="many_to_one"
)

if len(data) != original_rows:
    raise AssertionError("Join changed the number of order rows.")
if data["order_id"].duplicated().any():
    raise AssertionError("Join introduced duplicate order IDs.")

print(f"Orders loaded: {original_rows:,}")
print(f"Rows after joins: {len(data):,}")
print("Join validation: PASSED")

delivered = data[
    (data["status"] == "Delivered") &
    data["delivery_minutes"].notna() &
    (data["delivery_minutes"] >= 0)
].copy()

measurable_late = delivered[delivered["is_late"].isin([0, 1])].copy()

# 1. Delivery duration distribution
fig, ax = plt.subplots(figsize=(10, 6))
sns.histplot(delivered["delivery_minutes"], bins=30, kde=True, ax=ax)
mean_duration = delivered["delivery_minutes"].mean()
median_duration = delivered["delivery_minutes"].median()
ax.axvline(mean_duration, linestyle="--", label=f"Mean: {mean_duration:.1f} min")
ax.axvline(median_duration, linestyle=":", label=f"Median: {median_duration:.1f} min")
ax.set(title="QuickBite Delivery Duration Distribution",
       xlabel="Delivery duration (minutes)", ylabel="Number of orders")
ax.legend()
fig.tight_layout()
fig.savefig(CHARTS / "day3_delivery_duration.png", dpi=160)
plt.close(fig)

# 2. Late delivery heatmap by restaurant city and order hour
heat_data = measurable_late.dropna(subset=["city", "order_hour"]).copy()
heat_data["order_hour"] = heat_data["order_hour"].astype(int)
heat_data = heat_data[heat_data["order_hour"].between(0, 23)]

heatmap = heat_data.pivot_table(
    index="city", columns="order_hour", values="is_late",
    aggfunc="mean"
) * 100

fig, ax = plt.subplots(figsize=(16, max(5, len(heatmap) * 0.45)))
sns.heatmap(heatmap, cmap="YlOrRd", annot=True, fmt=".1f",
            linewidths=0.4, cbar_kws={"label": "Late deliveries (%)"},
            ax=ax)
ax.set(title="Late Delivery Percentage by City and Order Hour",
       xlabel="Order hour", ylabel="Restaurant city")
fig.tight_layout()
fig.savefig(CHARTS / "day3_late_delivery_heatmap.png", dpi=160)
plt.close(fig)

# 3. Late delivery percentage by rider vehicle type
vehicle_data = measurable_late.dropna(subset=["vehicle_type"]).copy()
vehicle_summary = vehicle_data.groupby("vehicle_type").agg(
    deliveries=("order_id", "count"),
    late_percentage=("is_late", lambda s: s.mean() * 100)
).sort_values("late_percentage", ascending=False)

fig, ax = plt.subplots(figsize=(10, 6))
if not vehicle_summary.empty:
    sns.barplot(data=vehicle_summary.reset_index(),
                x="vehicle_type", y="late_percentage", ax=ax)
    for i, row in enumerate(vehicle_summary.itertuples()):
        ax.text(i, row.late_percentage, f"n={row.deliveries}",
                ha="center", va="bottom", fontsize=9)
ax.set(title="Late Delivery Rate by Rider Vehicle Type",
       xlabel="Vehicle type", ylabel="Late deliveries (%)")
fig.tight_layout()
fig.savefig(CHARTS / "day3_late_by_vehicle.png", dpi=160)
plt.close(fig)

# 4. Average rating by delay band
rating_data = delivered.copy()
rating_data["delay_minutes"] = (
    rating_data["delivery_minutes"] - rating_data["promised_minutes"]
)
rating_data = rating_data[
    rating_data["delay_minutes"].notna() &
    rating_data["rating"].notna() &
    (rating_data["promised_minutes"] > 0)
].copy()

bands = [-np.inf, 0, 15, 30, np.inf]
labels = ["Early / On-time", "1–15 min late",
          "16–30 min late", "Over 30 min late"]
rating_data["delay_band"] = pd.cut(
    rating_data["delay_minutes"], bins=bands, labels=labels
)

rating_summary = rating_data.groupby(
    "delay_band", observed=False
).agg(
    average_rating=("rating", "mean"),
    sample_count=("order_id", "count")
).reindex(labels)

fig, ax = plt.subplots(figsize=(10, 6))
plot_rating = rating_summary.dropna(subset=["average_rating"]).reset_index()
if not plot_rating.empty:
    sns.barplot(data=plot_rating, x="delay_band",
                y="average_rating", ax=ax)
    for i, row in enumerate(plot_rating.itertuples()):
        ax.text(i, row.average_rating,
                f"n={row.sample_count}", ha="center", va="bottom")
ax.set(title="Average Customer Rating by Delivery Delay",
       xlabel="Delivery delay band", ylabel="Average rating")
fig.tight_layout()
fig.savefig(CHARTS / "day3_ratings_by_delay.png", dpi=160)
plt.close(fig)

# 5. Cancellation analysis by city and reason
cancelled = data[data["status"] == "Cancelled"].copy()
cancelled["cancel_reason"] = cancelled["cancel_reason"].fillna(
    "Not specified"
)
cancelled["city"] = cancelled["city"].fillna("Unknown city")

city_cancel = cancelled["city"].value_counts()
reason_cancel = cancelled["cancel_reason"].value_counts()
city_reason = pd.crosstab(cancelled["city"], cancelled["cancel_reason"])

fig, axes = plt.subplots(1, 2, figsize=(17, 7))
city_cancel.sort_values().plot(kind="barh", ax=axes[0])
axes[0].set(title="Cancellations by Restaurant City",
            xlabel="Cancelled orders", ylabel="City")

reason_cancel.sort_values().plot(kind="barh", ax=axes[1])
axes[1].set(title="Cancellations by Reason",
            xlabel="Cancelled orders", ylabel="Reason")
fig.tight_layout()
fig.savefig(CHARTS / "day3_cancellations.png", dpi=160)
plt.close(fig)

# Also save the detailed city-versus-reason table for inspection.
city_reason.to_csv(CHARTS / "day3_cancellations_city_reason.csv")

# 6. Promised versus actual delivery time by city
comparison = delivered.dropna(subset=["city", "promised_minutes"]).copy()
comparison = comparison[comparison["promised_minutes"] > 0]

city_time = comparison.groupby("city").agg(
    promised_average=("promised_minutes", "mean"),
    actual_average=("delivery_minutes", "mean"),
    sample_count=("order_id", "count")
).sort_values("actual_average", ascending=False)

fig, ax = plt.subplots(figsize=(12, max(6, len(city_time) * 0.45)))
if not city_time.empty:
    city_time[["promised_average", "actual_average"]].plot(
        kind="barh", ax=ax
    )
ax.set(title="Average Promised vs Actual Delivery Time by City",
       xlabel="Minutes", ylabel="Restaurant city")
ax.legend(["Promised", "Actual"])
fig.tight_layout()
fig.savefig(CHARTS / "day3_promised_vs_actual.png", dpi=160)
plt.close(fig)

# Generate evidence-based observations.
observations = []
if not vehicle_summary.empty:
    top_vehicle = vehicle_summary.index[0]
    top_vehicle_rate = vehicle_summary.iloc[0]["late_percentage"]
    top_vehicle_n = vehicle_summary.iloc[0]["deliveries"]
    observations.append(
        f"Vehicle type with highest observed late rate: {top_vehicle} "
        f"({top_vehicle_rate:.1f}%, n={top_vehicle_n}). "
        "Review its delivery conditions and sample size before acting."
    )

if not heat_data.empty:
    city_hour = heat_data.groupby(["city", "order_hour"]).agg(
        late_rate=("is_late", "mean"), n=("order_id", "count")
    )
    city_hour = city_hour[city_hour["n"] >= 10]
    if not city_hour.empty:
        worst = city_hour["late_rate"].idxmax()
        row = city_hour.loc[worst]
        observations.append(
            f"Highest late rate among city-hour groups with at least "
            f"10 measurable orders: {worst[0]}, hour {worst[1]} "
            f"({row['late_rate']*100:.1f}%, n={int(row['n'])})."
        )

if not cancelled.empty:
    top_reason = reason_cancel.index[0]
    observations.append(
        f"Most frequent cancellation reason: {top_reason} "
        f"({int(reason_cancel.iloc[0])} cancelled orders). "
        "Investigate the underlying process before choosing an intervention."
    )

if not observations:
    observations.append(
        "Insufficient grouped observations for reliable operational "
        "recommendations. Collect more measurable data."
    )

# Final integrity checks.
if sha256(ORDERS_FILE) != source_hash:
    raise AssertionError("Cleaned orders CSV changed during analysis.")

chart_names = [
    "day3_delivery_duration.png",
    "day3_late_delivery_heatmap.png",
    "day3_late_by_vehicle.png",
    "day3_ratings_by_delay.png",
    "day3_cancellations.png",
    "day3_promised_vs_actual.png"
]

missing_charts = [
    name for name in chart_names
    if not (CHARTS / name).exists() or (CHARTS / name).stat().st_size == 0
]
if missing_charts:
    raise AssertionError(f"Missing or empty charts: {missing_charts}")

if (data["status"] == "Cancelled").any():
    pass

report = [
    "QUICKBITE — DAY 3 OPERATIONAL ANALYSIS",
    "=" * 48,
    f"Input orders: {original_rows:,}",
    f"Rows after validated joins: {len(data):,}",
    f"Unique order IDs: {data['order_id'].nunique():,}",
    f"Delivered orders with valid durations: {len(delivered):,}",
    f"Measurable lateness observations: {len(measurable_late):,}",
    f"Cancelled orders: {len(cancelled):,}",
    f"Mean delivery duration: {mean_duration:.2f} minutes",
    f"Median delivery duration: {median_duration:.2f} minutes",
    "",
    "VEHICLE TYPE SUMMARY",
    vehicle_summary.to_string() if not vehicle_summary.empty else "No measurable vehicle data.",
    "",
    "RATING BY DELAY BAND",
    rating_summary.to_string(),
    "",
    "CITY DELIVERY TIME SUMMARY",
    city_time.to_string() if not city_time.empty else "No city comparison data.",
    "",
    "CANCELLATION REASONS",
    reason_cancel.to_string() if not reason_cancel.empty else "No cancellations.",
    "",
    "OBSERVATIONS — REVIEW BEFORE MAKING OPERATIONAL CHANGES",
    *[f"- {item}" for item in observations],
    "",
    "LIMITATIONS",
    "- Lateness rates exclude orders without measurable is_late values.",
    "- Vehicle analysis excludes orders without an assigned rider.",
    "- Rating analysis excludes missing ratings and unmeasurable delays.",
    "- City-hour heatmap represents groups with measurable observations only.",
    "- Group differences are descriptive associations, not proof of causation.",
    "- Small sample sizes may make percentages unstable.",
    "",
    "VALIDATION",
    "- Join cardinality: many-to-one validated.",
    "- Order row count preserved: PASS.",
    "- Duplicate order IDs after joins: NONE.",
    "- Cleaned CSV unchanged: PASS.",
    "- Six required chart files generated: PASS."
]

report_path = REPORTS / "QuickBite_Day3_Operational_Report.txt"
report_path.write_text("\n".join(report), encoding="utf-8")

print("\nDAY 3 ANALYSIS COMPLETED")
print(f"Orders: {len(data):,}")
print(f"Valid delivered durations: {len(delivered):,}")
print(f"Measurable lateness records: {len(measurable_late):,}")
print(f"Cancelled orders: {len(cancelled):,}")
print("\nCharts:")
for name in chart_names:
    print(f"  PASS: {name}")
print(f"\nReport: {report_path}")
print("All integrity checks passed.")
