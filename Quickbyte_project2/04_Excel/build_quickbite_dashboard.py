from pathlib import Path
import re
import pandas as pd

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.chart import BarChart, DoughnutChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.utils import get_column_letter

ROOT = Path.cwd()
CLEAN = ROOT / "02_Cleaned_Data" / "QuickBite_Orders_Clean.csv"
RESTAURANTS = ROOT / "01_Raw_Data" / "p2_restaurants.csv"
RIDERS = ROOT / "01_Raw_Data" / "p2_riders.csv"
OUTPUT_DIR = ROOT / "04_Excel"
OUTPUT = OUTPUT_DIR / "QuickBite_KPI_Dashboard.xlsx"

for path in (CLEAN, RESTAURANTS, RIDERS):
    if not path.is_file():
        raise FileNotFoundError(f"Required input file missing: {path}")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

orders = pd.read_csv(CLEAN, low_memory=False)
restaurants = pd.read_csv(RESTAURANTS, low_memory=False)
riders = pd.read_csv(RIDERS, low_memory=False)

def find_column(df, candidates, description):
    for name in candidates:
        if name in df.columns:
            return name
    raise KeyError(
        f"Could not find {description}. Available columns: {list(df.columns)}"
    )

restaurant_id = find_column(restaurants, ["restaurant_id"], "restaurant ID")
restaurant_city = find_column(
    restaurants, ["city", "restaurant_city"], "restaurant city"
)
rider_id = find_column(riders, ["rider_id"], "rider ID")
vehicle_col = find_column(
    riders, ["vehicle_type", "vehicle", "rider_vehicle_type"], "rider vehicle type"
)

if orders["order_id"].duplicated().any():
    raise ValueError("Duplicate order IDs found in cleaned data.")

if restaurants[restaurant_id].duplicated().any():
    raise ValueError("Duplicate restaurant IDs found in lookup data.")

if riders[rider_id].duplicated().any():
    raise ValueError("Duplicate rider IDs found in lookup data.")

data = orders.merge(
    restaurants[[restaurant_id, restaurant_city]],
    on="restaurant_id",
    how="left",
    validate="many_to_one",
)

data = data.merge(
    riders[[rider_id, vehicle_col]],
    on="rider_id",
    how="left",
    validate="many_to_one",
)

if len(data) != len(orders) or data["order_id"].nunique() != len(orders):
    raise ValueError("Lookup joins changed the order row count or uniqueness.")

data = data.rename(columns={
    restaurant_city: "restaurant_city",
    vehicle_col: "vehicle_type",
})

late_text = data["is_late"].astype("string").str.strip().str.lower()
data["is_late"] = late_text.map({
    "true": 1, "false": 0,
    "1": 1, "0": 0,
    "1.0": 1, "0.0": 0,
})

for col in ["delivery_minutes", "net_revenue", "order_value", "discount",
            "delivery_fee", "items_count", "promised_minutes"]:
    if col in data.columns:
        data[col] = pd.to_numeric(data[col], errors="coerce")

data["coupon_group"] = data["coupon_code"].fillna("").astype(str).str.strip()
data.loc[data["coupon_group"] == "", "coupon_group"] = "(No coupon)"

def rate(series):
    return series.mean() * 100 if series.count() else None

# Summary tables
monthly = (
    data.groupby("order_month", dropna=False)
    .agg(
        total_orders=("order_id", "count"),
        delivered_orders=("status", lambda s: (s == "Delivered").sum()),
        cancelled_orders=("status", lambda s: (s == "Cancelled").sum()),
        avg_delivery_minutes=("delivery_minutes", "mean"),
        measurable_lateness=("is_late", "count"),
        late_deliveries=("is_late", "sum"),
        net_revenue=("net_revenue", "sum"),
    )
    .reset_index()
    .sort_values("order_month", na_position="last")
)
monthly["late_rate_percent"] = (
    monthly["late_deliveries"] / monthly["measurable_lateness"] * 100
)

city = (
    data.groupby("restaurant_city", dropna=False)
    .agg(
        total_orders=("order_id", "count"),
        delivered_orders=("status", lambda s: (s == "Delivered").sum()),
        cancelled_orders=("status", lambda s: (s == "Cancelled").sum()),
        avg_delivery_minutes=("delivery_minutes", "mean"),
        late_deliveries=("is_late", "sum"),
        measurable_lateness=("is_late", "count"),
        net_revenue=("net_revenue", "sum"),
    )
    .reset_index()
)
city["cancellation_rate_percent"] = (
    city["cancelled_orders"] / city["total_orders"] * 100
)
city["late_rate_percent"] = (
    city["late_deliveries"] / city["measurable_lateness"] * 100
)
city = city.sort_values("total_orders", ascending=False)

status = (
    data.groupby("status", dropna=False)
    .agg(
        total_orders=("order_id", "count"),
        net_revenue=("net_revenue", "sum"),
    )
    .reset_index()
)

vehicle_data = data[data["is_late"].notna() & data["vehicle_type"].notna()]
vehicle = (
    vehicle_data.groupby("vehicle_type", dropna=False)
    .agg(
        measurable_deliveries=("is_late", "count"),
        late_deliveries=("is_late", "sum"),
        avg_delivery_minutes=("delivery_minutes", "mean"),
    )
    .reset_index()
)
vehicle["late_rate_percent"] = (
    vehicle["late_deliveries"] / vehicle["measurable_deliveries"] * 100
)
vehicle = vehicle.sort_values("late_rate_percent", ascending=False)

coupon = (
    data.groupby("coupon_group", dropna=False)
    .agg(
        total_orders=("order_id", "count"),
        delivered_orders=("status", lambda s: (s == "Delivered").sum()),
        cancelled_orders=("status", lambda s: (s == "Cancelled").sum()),
        net_revenue=("net_revenue", "sum"),
        avg_rating=("rating", "mean"),
    )
    .reset_index()
    .sort_values("total_orders", ascending=False)
)

# Dashboard KPI values
total_orders = len(data)
delivered_orders = int((data["status"] == "Delivered").sum())
cancelled_orders = int((data["status"] == "Cancelled").sum())
cancellation_rate = cancelled_orders / total_orders * 100
avg_delivery = data.loc[data["status"] == "Delivered", "delivery_minutes"].mean()
late_rate = rate(data["is_late"])
total_revenue = data["net_revenue"].sum()
missing_riders = int(data.loc[
    data["status"] == "Cancelled", "rider_id"
].isna().sum())

# Workbook and theme
wb = Workbook()
dashboard = wb.active
dashboard.title = "Dashboard"

navy = "17365D"
blue = "1F4E78"
light_blue = "D9EAF7"
pale = "EEF4FA"
white = "FFFFFF"
grey = "666666"
green = "548235"
orange = "C65911"
thin_grey = Side(style="thin", color="D9E1F2")

def setup_sheet(ws, title, subtitle=None):
    ws.sheet_view.showGridLines = False
    ws.merge_cells("A1:F1")
    cell = ws["A1"]
    cell.value = title
    cell.fill = PatternFill("solid", fgColor=navy)
    cell.font = Font(name="Aptos Display", size=18, bold=True, color=white)
    cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 34
    if subtitle:
        ws.merge_cells("A2:F2")
        ws["A2"] = subtitle
        ws["A2"].font = Font(name="Aptos", size=10, italic=True, color=grey)
        ws["A2"].alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[2].height = 28

def write_table(ws, df, title, table_name, note=None):
    setup_sheet(ws, title, note)
    start_row = 4

    for col_idx, column in enumerate(df.columns, 1):
        cell = ws.cell(start_row, col_idx, str(column))
        cell.fill = PatternFill("solid", fgColor=blue)
        cell.font = Font(bold=True, color=white)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=thin_grey)

    for row_idx, row in enumerate(df.itertuples(index=False, name=None), start_row + 1):
        for col_idx, value in enumerate(row, 1):
            if pd.isna(value):
                value = None
            elif hasattr(value, "item"):
                value = value.item()
            cell = ws.cell(row_idx, col_idx, value)
            cell.alignment = Alignment(vertical="center")
            if row_idx % 2 == 0:
                cell.fill = PatternFill("solid", fgColor=pale)

    end_row = start_row + len(df)
    end_col = len(df.columns)

    if len(df) > 0 and end_col > 0:
        ref = f"A{start_row}:{get_column_letter(end_col)}{end_row}"
        table = Table(displayName=table_name, ref=ref)
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        ws.add_table(table)

    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A{start_row}:{get_column_letter(end_col)}{end_row}"

    for col_idx, column in enumerate(df.columns, 1):
        values = [str(column)] + [
            "" if pd.isna(v) else str(v)
            for v in df.iloc[:, col_idx - 1].head(250)
        ]
        width = min(max(max(map(len, values)) + 3, 14), 32)
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    ws.row_dimensions[start_row].height = 30
    return ws

# Dashboard
setup_sheet(
    dashboard,
    "QUICKBITE | OPERATIONS KPI DASHBOARD",
    "Food delivery operations and customer analytics | Source: validated cleaned orders",
)
dashboard.sheet_view.zoomScale = 85

def add_kpi(label, value, top_left, number_format=None, fill=light_blue):
    from openpyxl.utils.cell import coordinate_to_tuple
    row, col = coordinate_to_tuple(top_left)
    dashboard.merge_cells(start_row=row, start_column=col,
                          end_row=row, end_column=col + 1)
    dashboard.merge_cells(start_row=row + 1, start_column=col,
                          end_row=row + 2, end_column=col + 1)
    heading = dashboard.cell(row, col, label.upper())
    heading.fill = PatternFill("solid", fgColor=blue)
    heading.font = Font(bold=True, color=white, size=10)
    heading.alignment = Alignment(horizontal="center", vertical="center")
    result = dashboard.cell(row + 1, col, value)
    result.fill = PatternFill("solid", fgColor=fill)
    result.font = Font(bold=True, color=navy, size=19)
    result.alignment = Alignment(horizontal="center", vertical="center")
    if number_format:
        result.number_format = number_format

for col in range(1, 7):
    dashboard.column_dimensions[get_column_letter(col)].width = 18

add_kpi("Total Orders", total_orders, "A4", "#,##0")
add_kpi("Delivered Orders", delivered_orders, "C4", "#,##0")
add_kpi("Cancelled Orders", cancelled_orders, "E4", "#,##0")
add_kpi("Cancellation Rate", cancellation_rate, "A8", '0.00"%"')
add_kpi("Avg Delivery Time", avg_delivery, "C8", '0.00" min"')
add_kpi("Late Delivery Rate", late_rate, "E8", '0.00"%"')
add_kpi("Net Revenue", total_revenue, "A12", '#,##0.00')

dashboard.merge_cells("C12:F12")
dashboard["C12"] = (
    f"Missing rider assignments: {missing_riders:,} cancelled orders"
)
dashboard["C12"].font = Font(bold=True, color=orange, size=11)
dashboard["C12"].alignment = Alignment(vertical="center", wrap_text=True)

# Summary sheets
write_table(
    wb.create_sheet("Monthly_Summary"), monthly,
    "MONTHLY PERFORMANCE", "MonthlySummary",
    "Late rate uses only deliveries with measurable lateness.",
)
write_table(
    wb.create_sheet("City_Summary"), city,
    "CITY PERFORMANCE", "CitySummary",
    "City refers to restaurant city. Late rate excludes unmeasurable deliveries.",
)
write_table(
    wb.create_sheet("Status_Summary"), status,
    "ORDER STATUS SUMMARY", "StatusSummary",
    "Cancelled orders have zero net revenue under the cleaning rules.",
)
write_table(
    wb.create_sheet("Vehicle_Summary"), vehicle,
    "VEHICLE PERFORMANCE", "VehicleSummary",
    "Includes only deliveries with a known rider vehicle and measurable lateness.",
)
write_table(
    wb.create_sheet("Coupon_Summary"), coupon,
    "COUPON PERFORMANCE", "CouponSummary",
    "Coupon groups describe order-level activity; results do not establish coupon causation.",
)

export_data = data.drop(columns=["coupon_group"])
write_table(
    wb.create_sheet("Cleaned_Orders"), export_data,
    "CLEANED ORDERS + LOOKUP FIELDS", "CleanedOrders",
    "All 14,673 cleaned orders retained. Added restaurant city and rider vehicle for analysis.",
)

# Dashboard charts
monthly_ws = wb["Monthly_Summary"]
status_ws = wb["Status_Summary"]
vehicle_ws = wb["Vehicle_Summary"]

chart = BarChart()
chart.type = "col"
chart.style = 10
chart.title = "Monthly Order Volume"
chart.y_axis.title = "Orders"
chart.x_axis.title = "Order Month"
chart.height = 7
chart.width = 13
chart.add_data(
    Reference(monthly_ws, min_col=2, max_col=2,
              min_row=4, max_row=4 + len(monthly)),
    titles_from_data=True,
)
chart.set_categories(
    Reference(monthly_ws, min_col=1, min_row=5,
              max_row=4 + len(monthly))
)
dashboard.add_chart(chart, "A16")

chart2 = DoughnutChart()
chart2.title = "Delivered vs Cancelled"
chart2.style = 10
chart2.height = 7
chart2.width = 11
chart2.add_data(
    Reference(status_ws, min_col=2, min_row=4, max_row=4 + len(status)),
    titles_from_data=True,
)
chart2.set_categories(
    Reference(status_ws, min_col=1, min_row=5, max_row=4 + len(status))
)
chart2.dataLabels = DataLabelList()
chart2.dataLabels.showPercent = True
chart2.dataLabels.showLeaderLines = True
dashboard.add_chart(chart2, "H16")

chart3 = BarChart()
chart3.type = "bar"
chart3.style = 11
chart3.title = "Late Delivery Rate by Vehicle"
chart3.x_axis.title = "Late deliveries (%)"
chart3.y_axis.title = "Vehicle"
chart3.height = 8
chart3.width = 13
chart3.add_data(
    Reference(vehicle_ws, min_col=5, max_col=5,
              min_row=4, max_row=4 + len(vehicle)),
    titles_from_data=True,
)
chart3.set_categories(
    Reference(vehicle_ws, min_col=1, min_row=5,
              max_row=4 + len(vehicle))
)
dashboard.add_chart(chart3, "A31")

dashboard.merge_cells("H31:M31")
dashboard["H31"] = "INTERPRETATION NOTES"
dashboard["H31"].font = Font(bold=True, color=white, size=12)
dashboard["H31"].fill = PatternFill("solid", fgColor=blue)

notes = [
    "• 494 cancelled orders have no rider assignment.",
    "• Late-rate calculations exclude records without measurable lateness.",
    "• Vehicle comparisons exclude missing rider/vehicle assignments.",
    "• City analysis uses restaurant city, not customer city.",
    "• Associations in this workbook do not prove causation.",
]
for i, note in enumerate(notes, 32):
    dashboard.merge_cells(start_row=i, start_column=8, end_row=i, end_column=13)
    cell = dashboard.cell(i, 8, note)
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    cell.font = Font(size=10, color=grey)
    dashboard.row_dimensions[i].height = 27

dashboard.freeze_panes = "A4"

# Save and reopen for verification
wb.save(OUTPUT)

check = load_workbook(OUTPUT, data_only=False)
expected_sheets = {
    "Dashboard", "Monthly_Summary", "City_Summary", "Status_Summary",
    "Vehicle_Summary", "Coupon_Summary", "Cleaned_Orders",
}
if set(check.sheetnames) != expected_sheets:
    raise AssertionError(f"Unexpected workbook sheets: {check.sheetnames}")

if check["Cleaned_Orders"].max_row != len(orders) + 4:
    raise AssertionError("Cleaned orders sheet row count is incorrect.")

if len(check["Dashboard"]._charts) < 3:
    raise AssertionError("Dashboard must contain at least three charts.")

print("=== QUICKBITE EXCEL DASHBOARD BUILD ===")
print(f"Input orders: {len(orders):,}")
print(f"Rows after lookup joins: {len(data):,}")
print(f"Unique order IDs: {data['order_id'].nunique():,}")
print(f"Delivered: {delivered_orders:,}")
print(f"Cancelled: {cancelled_orders:,}")
print(f"Cancellation rate: {cancellation_rate:.2f}%")
print(f"Average delivery time: {avg_delivery:.2f} minutes")
print(f"Measurable late rate: {late_rate:.2f}%")
print(f"Net revenue: {total_revenue:,.2f}")
print(f"Workbook sheets: {', '.join(check.sheetnames)}")
print(f"Dashboard charts: {len(check['Dashboard']._charts)}")
print(f"Output: {OUTPUT}")
print("PASS: Workbook saved, reopened, and verified.")
