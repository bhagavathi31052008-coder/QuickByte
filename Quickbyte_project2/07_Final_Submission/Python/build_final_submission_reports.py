from pathlib import Path
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Inches, Pt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image
)


ROOT = Path(__file__).resolve().parent
SUBMISSION = ROOT / "08_Final_Submission"
DOCX_SOURCE = ROOT / "07_Reports" / "QuickBite_Process_Report.docx"
DOCX_FINAL = SUBMISSION / "QuickBite_Final_Process_Report.docx"
PDF_FINAL = SUBMISSION / "QuickBite_Final_Process_Report.pdf"

doc = Document(DOCX_SOURCE)
doc.add_page_break()
doc.add_heading("Excel Native PivotTable Update", 0)
doc.add_paragraph(
    "This addendum records the final native Excel PivotTable integration. "
    "The final dashboard workbook contains five genuine Excel PivotTables "
    "on separate worksheet tabs. These are native PivotTables backed by "
    "pivot caches and pivot records, not ordinary formatted summary tables."
)

rows = [
    ["PivotTable", "Row field", "Value fields / aggregation"],
    ["Monthly Performance", "order_month", "Count of order_id; Sum of net_revenue; Average of delivery_minutes"],
    ["City Performance", "restaurant_city", "Count of order_id; Sum of is_late; Average of delivery_minutes"],
    ["Order Status", "status", "Count of order_id; Sum of net_revenue"],
    ["Vehicle Performance", "vehicle_type", "Count of order_id; Sum of is_late; Average of delivery_minutes"],
    ["Coupon Performance", "coupon_code", "Count of order_id; Sum of net_revenue; Average of rating"],
]

table = doc.add_table(rows=0, cols=3)
table.style = "Table Grid"
table.alignment = WD_TABLE_ALIGNMENT.CENTER
for r, row in enumerate(rows):
    cells = table.add_row().cells
    for c, value in enumerate(row):
        cells[c].text = value
        for paragraph in cells[c].paragraphs:
            for run in paragraph.runs:
                run.font.size = Pt(8)
                if r == 0:
                    run.bold = True

doc.add_heading("Verification and reconciliation", 1)
doc.add_paragraph(
    "Source: QuickBite_Orders_Clean.csv with restaurant-city and rider-vehicle "
    "lookups. The source contains 14,673 order rows: 13,436 Delivered and "
    "1,237 Cancelled. Pivot row and grand totals are reconciled against these "
    "underlying source counts. Late-delivery sums and vehicle/city averages "
    "exclude blank late-delivery values in accordance with the delivered-data "
    "measurement rule."
)
doc.add_paragraph(
    "The existing Dashboard sheet, KPI cards, and three dashboard charts are "
    "preserved in the final workbook. The separate pivot worksheets provide "
    "interactive monthly, city, status, vehicle, and coupon analysis."
)
doc.add_paragraph(
    f"Workbook update date: {date.today().strftime('%d %B %Y')}"
)
doc.save(DOCX_FINAL)

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="FinalTitle",
    parent=styles["Title"],
    alignment=1,
    textColor=colors.HexColor("#17365D"),
    fontName="Helvetica-Bold",
))

pdf_doc = SimpleDocTemplate(
    str(PDF_FINAL),
    pagesize=A4,
    rightMargin=18 * mm,
    leftMargin=18 * mm,
    topMargin=16 * mm,
    bottomMargin=16 * mm,
)

story = [
    Paragraph("QuickBite Final Process Report", styles["FinalTitle"]),
    Spacer(1, 6 * mm),
    Paragraph(
        "LogicByte Data Analytics Internship | Batch 011",
        styles["Heading2"],
    ),
    Spacer(1, 6 * mm),
    Paragraph(
        "Excel Native PivotTable Update",
        styles["Heading1"],
    ),
    Paragraph(
        "The final dashboard workbook contains five genuine Excel PivotTables "
        "backed by native pivot caches and pivot records. They are not ordinary "
        "formatted tables or pandas summary tables.",
        styles["BodyText"],
    ),
    Spacer(1, 4 * mm),
]

pdf_rows = [[Paragraph(str(v), styles["BodyText"]) for v in row] for row in rows]
pdf_table = Table(pdf_rows, repeatRows=1, colWidths=[38 * mm, 38 * mm, 98 * mm])
pdf_table.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF4FA")]),
]))
story += [pdf_table, Spacer(1, 5 * mm)]
story += [
    Paragraph("Verification and reconciliation", styles["Heading1"]),
    Paragraph(
        "Source: QuickBite_Orders_Clean.csv joined with restaurant city and "
        "rider vehicle lookups. The source contains 14,673 order rows: "
        "13,436 Delivered and 1,237 Cancelled.",
        styles["BodyText"],
    ),
    Spacer(1, 3 * mm),
    Paragraph(
        "Pivot row and grand totals reconcile to the underlying cleaned dataset. "
        "Late-delivery fields use only measurable is_late values; city and vehicle "
        "averages use measurable delivery durations.",
        styles["BodyText"],
    ),
    Spacer(1, 3 * mm),
    Paragraph(
        "The existing Dashboard sheet, KPI cards, and three dashboard charts "
        "are preserved in the final workbook.",
        styles["BodyText"],
    ),
    Spacer(1, 3 * mm),
    Paragraph(
        f"Workbook update date: {date.today().strftime('%d %B %Y')}",
        styles["BodyText"],
    ),
]

pdf_doc.build(story)
print(f"Final DOCX: {DOCX_FINAL}")
print(f"Final PDF: {PDF_FINAL}")
