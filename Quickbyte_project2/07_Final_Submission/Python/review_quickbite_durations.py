import csv
import math
from pathlib import Path

path = Path("02_Cleaned_Data/QuickBite_Orders_Clean.csv")
output = Path("07_Reports/QuickBite_Day2_Duration_Outlier_Review.txt")

values = []

with path.open(encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        if row["status"] != "Delivered":
            continue
        try:
            value = float(row["delivery_minutes"])
            if math.isfinite(value) and value >= 0:
                values.append((value, row["order_id"]))
        except (ValueError, TypeError):
            pass

if not values:
    raise SystemExit("No valid delivered durations found.")

durations = sorted(v for v, _ in values)

def percentile(data, p):
    position = (len(data) - 1) * p
    lower = int(position)
    upper = min(lower + 1, len(data) - 1)
    fraction = position - lower
    return data[lower] * (1 - fraction) + data[upper] * fraction

q1 = percentile(durations, 0.25)
median = percentile(durations, 0.50)
q3 = percentile(durations, 0.75)
iqr = q3 - q1
lower = q1 - 1.5 * iqr
upper = q3 + 1.5 * iqr

potential = [(v, oid) for v, oid in values if v < lower or v > upper]

lines = [
    "QUICKBITE - DELIVERY DURATION OUTLIER REVIEW",
    "=" * 48,
    f"Valid delivered durations: {len(durations):,}",
    f"Minimum: {min(durations):.2f} minutes",
    f"Q1: {q1:.2f} minutes",
    f"Median: {median:.2f} minutes",
    f"Q3: {q3:.2f} minutes",
    f"Maximum: {max(durations):.2f} minutes",
    f"IQR: {iqr:.2f} minutes",
    f"Potential lower outlier boundary: {lower:.2f} minutes",
    f"Potential upper outlier boundary: {upper:.2f} minutes",
    f"Potential IQR outliers: {len(potential):,}",
    "",
    "Potential outlier orders (duration, order_id):",
]

for duration, order_id in sorted(potential, reverse=True):
    lines.append(f"{duration:.2f}, {order_id}")

lines += [
    "",
    "INTERPRETATION:",
    "IQR outliers are candidates for investigation, not confirmed errors.",
    "No records were removed, changed, or imputed.",
    "Review unusually long durations against source timestamps and business context."
]

output.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
print(f"\nReport saved to: {output}")
