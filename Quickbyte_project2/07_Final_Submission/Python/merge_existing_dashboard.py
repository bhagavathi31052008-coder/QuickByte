from copy import copy
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "04_Excel" / "QuickBite_KPI_Dashboard.xlsx"
FINAL = ROOT / "08_Final_Submission" / "QuickBite_Final_KPI_Dashboard.xlsx"

source_wb = load_workbook(SOURCE, data_only=False)
final_wb = load_workbook(FINAL, data_only=False)


def copy_sheet(source, target):
    for row in source.iter_rows():
        for cell in row:
            new = target[cell.coordinate]
            new.value = cell.value
            if cell.has_style:
                new.font = copy(cell.font)
                new.fill = copy(cell.fill)
                new.border = copy(cell.border)
                new.alignment = copy(cell.alignment)
                new.number_format = cell.number_format
                new.protection = copy(cell.protection)

    for merged in source.merged_cells.ranges:
        target.merge_cells(str(merged))

    for key, dimension in source.column_dimensions.items():
        target.column_dimensions[key].width = dimension.width
        target.column_dimensions[key].hidden = dimension.hidden

    for index, dimension in source.row_dimensions.items():
        target.row_dimensions[index].height = dimension.height
        target.row_dimensions[index].hidden = dimension.hidden

    target.freeze_panes = source.freeze_panes
    target.sheet_view.showGridLines = source.sheet_view.showGridLines
    target.sheet_view.zoomScale = source.sheet_view.zoomScale

    for chart in source._charts:
        target.add_chart(copy(chart), chart.anchor)


for name in (
    "Dashboard",
    "Monthly_Summary",
    "City_Summary",
    "Status_Summary",
    "Vehicle_Summary",
    "Coupon_Summary",
):
    if name in final_wb.sheetnames:
        del final_wb[name]
    target = final_wb.create_sheet(name)
    copy_sheet(source_wb[name], target)

final_wb.save(FINAL)
print("Copied existing KPI dashboard, three charts, and five static summary sheets.")
