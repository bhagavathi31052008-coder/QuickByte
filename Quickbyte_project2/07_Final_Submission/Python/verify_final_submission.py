from pathlib import Path
from zipfile import ZipFile
import pandas as pd
from docx import Document
from pypdf import PdfReader
from openpyxl import load_workbook
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
SUB = ROOT / "08_Final_Submission"

workbook = SUB / "Excel" / "QuickBite_Final_KPI_Dashboard.xlsx"
docx = SUB / "Reports" / "QuickBite_Final_Process_Report.docx"
pdf = SUB / "Reports" / "QuickBite_Final_Process_Report.pdf"
source = SUB / "Cleaned_Data" / "QuickBite_Orders_Clean.csv"

checks = []

df = pd.read_csv(source)
checks.append(("Cleaned source rows", len(df) == 14673, len(df)))
checks.append(("Unique order IDs", df["order_id"].nunique() == 14673, df["order_id"].nunique()))
checks.append(("Delivered count", int((df["status"] == "Delivered").sum()) == 13436, int((df["status"] == "Delivered").sum())))
checks.append(("Cancelled count", int((df["status"] == "Cancelled").sum()) == 1237, int((df["status"] == "Cancelled").sum())))
checks.append(("Measurable lateness count", int(df["is_late"].notna().sum()) == 13378, int(df["is_late"].notna().sum())))

wb = load_workbook(workbook, data_only=False)
pivot_names = ["Pivot_Monthly", "Pivot_City", "Pivot_Status", "Pivot_Vehicle", "Pivot_Coupon"]
for name in pivot_names:
    checks.append((f"Sheet exists: {name}", name in wb.sheetnames, name in wb.sheetnames))
    if name in wb.sheetnames:
        count = len(wb[name]._pivots)
        checks.append((f"Native PivotTable objects: {name}", count == 1, count))

checks.append(("Dashboard exists", "Dashboard" in wb.sheetnames, "Dashboard" in wb.sheetnames))
checks.append(("Three dashboard charts", len(wb["Dashboard"]._charts) == 3, len(wb["Dashboard"]._charts)))

with ZipFile(workbook) as archive:
    names = archive.namelist()
    pivot_tables = len([name for name in names if name.startswith("xl/pivotTables/pivotTable") and name.endswith(".xml")])
    pivot_caches = len([name for name in names if name.startswith("xl/pivotCache/pivotCacheDefinition") and name.endswith(".xml")])
checks.append(("PivotTable XML parts", pivot_tables == 5, pivot_tables))
checks.append(("PivotCache XML parts", pivot_caches == 5, pivot_caches))

with ZipFile(workbook) as archive:
    cache_definitions = [
        name for name in archive.namelist()
        if name.startswith("xl/pivotCache/pivotCacheDefinition")
        and name.endswith(".xml")
    ]
    wrong_ranges = 0
    correct_ranges = 0
    stale_ranges = 0
    for name in cache_definitions:
        text = archive.read(name).decode("utf-8")
        correct_ranges += int("A1:W14674" in text)
        stale_ranges += int("A1:W114674" in text)
        wrong_ranges += int("A1:W14674" not in text)
checks.append(("Correct pivot cache ranges", correct_ranges == 5 and wrong_ranges == 0, correct_ranges))
checks.append(("No stale pivot cache ranges", stale_ranges == 0, stale_ranges))

doc = Document(docx)
checks.append(("DOCX opens", len(doc.paragraphs) > 0, len(doc.paragraphs)))
reader = PdfReader(pdf)
checks.append(("PDF opens", len(reader.pages) > 0, len(reader.pages)))

failed = [check for check in checks if not check[1]]

lines = ["QUICKBITE FINAL SUBMISSION VERIFICATION", "=" * 42]
for name, passed, actual in checks:
    lines.append(f"{'PASS' if passed else 'FAIL'}: {name} ({actual})")
lines.append("")
lines.append("OVERALL: " + ("PASS" if not failed else "FAIL"))

report = SUB / "Final_Verification_Report.txt"
report.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
if failed:
    raise SystemExit(1)
