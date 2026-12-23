import csv
import json
from pathlib import Path
from datetime import datetime
from collections import Counter

root = Path.cwd()
raw = root / "01_Raw_Data"
clean = root / "02_Cleaned_Data" / "QuickBite_Orders_Clean.csv"
notebook = root / "03_Python" / "QuickBite_Analysis.ipynb"
report = root / "07_Reports" / "QuickBite_Day2_Cleaning_Report.txt"

expected = [
    "order_id", "customer_id", "restaurant_id", "rider_id",
    "order_time", "order_month", "order_hour", "promised_minutes",
    "delivered_time", "delivery_minutes", "is_late", "status",
    "cancel_reason", "items_count", "order_value", "discount",
    "delivery_fee", "net_revenue", "coupon_code", "payment_mode", "rating"
]

def dt(v):
    try:
        return datetime.fromisoformat(v.strip()) if v else None
    except (ValueError, TypeError):
        return None

def num(v):
    try:
        return float(v) if v not in ("", None) else None
    except (ValueError, TypeError):
        return None

print("\n=== QUICKBITE DAY 2 VALIDATION ===")

with clean.open(encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    headers = reader.fieldnames
    rows = list(reader)

print("Rows:", len(rows))
print("Columns:", len(headers or []))
print("Correct schema order:", headers == expected)
ids = [r["order_id"] for r in rows]
print("Unique order IDs:", len(ids) == len(set(ids)))

status_counts = Counter(r["status"] for r in rows)
print("Statuses:", dict(status_counts))

issues = Counter()

for r in rows:
    start = dt(r["order_time"])
    end = dt(r["delivered_time"])
    duration = num(r["delivery_minutes"])
    late = r["is_late"]
    revenue = num(r["net_revenue"])

    if start is None:
        issues["invalid_order_time"] += 1
    else:
        if r["order_month"] != start.strftime("%Y-%m"):
            issues["incorrect_order_month"] += 1
        if r["order_hour"] != str(start.hour):
            issues["incorrect_order_hour"] += 1

    if late not in ("", "0", "1"):
        issues["invalid_late_flag"] += 1

    if r["status"] == "Cancelled":
        if duration is not None:
            issues["cancelled_duration_not_null"] += 1
        if late != "":
            issues["cancelled_late_flag_not_null"] += 1
        if revenue is None or abs(revenue) > 0.001:
            issues["cancelled_revenue_not_zero"] += 1

    elif r["status"] == "Delivered":
        valid = start is not None and end is not None and end >= start
        promised = num(r["promised_minutes"])

        if valid:
            actual = (end - start).total_seconds() / 60
            if duration is None or abs(duration - actual) > 0.01:
                issues["incorrect_delivery_duration"] += 1
            if promised is not None:
                expected_late = "1" if actual > promised else "0"
                if late != expected_late:
                    issues["incorrect_late_flag"] += 1
        else:
            if duration is not None:
                issues["invalid_interval_duration_not_null"] += 1
            if late != "":
                issues["invalid_interval_late_flag_not_null"] += 1

        values = [num(r[k]) for k in ("order_value", "discount", "delivery_fee")]
        if all(v is not None for v in values):
            expected_revenue = values[0] - values[1] + values[2]
            if revenue is None or abs(revenue - expected_revenue) > 0.01:
                issues["incorrect_delivered_revenue"] += 1
        else:
            issues["missing_revenue_inputs"] += 1
    else:
        issues["unexpected_status"] += 1

print("\nCalculation issues:")
print(dict(issues) if issues else "None detected")

def master_ids(filename, key):
    with (raw / filename).open(encoding="utf-8-sig", newline="") as f:
        return {r[key] for r in csv.DictReader(f)}

customers = master_ids("p2_customers.csv", "customer_id")
restaurants = master_ids("p2_restaurants.csv", "restaurant_id")
riders = master_ids("p2_riders.csv", "rider_id")

fk = Counter()
for r in rows:
    if r["customer_id"] not in customers:
        fk["customer_id"] += 1
    if r["restaurant_id"] not in restaurants:
        fk["restaurant_id"] += 1
    if r["rider_id"] and r["rider_id"] not in riders:
        fk["rider_id"] += 1

print("Foreign key issues:", dict(fk) if fk else "None")

nb = json.loads(notebook.read_text(encoding="utf-8"))
cells = nb.get("cells", [])
codes = [c for c in cells if c.get("cell_type") == "code"]
print("\nNotebook code cells:", len(codes))
print("Executed cells:", sum(c.get("execution_count") is not None for c in codes))
print("Error outputs:", sum(
    1 for c in codes for o in c.get("outputs", [])
    if o.get("output_type") == "error"
))
print("TODO markers:", sum(
    "".join(c.get("source", [])).lower().count("todo") for c in cells
))

print("\n=== DAY 2 REPORT ===")
print("Report exists:", report.exists())
if report.exists():
    print(report.read_text(encoding="utf-8", errors="replace"))

print("\n=== VALIDATION COMPLETE ===")
