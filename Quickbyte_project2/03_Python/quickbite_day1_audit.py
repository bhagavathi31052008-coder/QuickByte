"""Read-only Day 1 data audit for the QuickBite project."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
import sys
from typing import Any

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill


PROJECT_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_DIR / "01_Raw_Data"
REPORT_DIR = PROJECT_DIR / "07_Reports"

DATASETS = {
    "Orders": ("p2_orders.csv", "order_id"),
    "Customers": ("p2_customers.csv", "customer_id"),
    "Restaurants": ("p2_restaurants.csv", "restaurant_id"),
    "Riders": ("p2_riders.csv", "rider_id"),
}
DESCRIPTIONS = {
    "Orders": "Order-level transactions, order status, timestamps, charges, and ratings.",
    "Customers": "Customer master records and signup/profile attributes.",
    "Restaurants": "Restaurant master records and location/business attributes.",
    "Riders": "Rider master records, location, vehicle, and joining date.",
}
EXPECTED_STATUS = {"delivered", "cancelled"}
AMBIGUOUS_NUMERIC_DATE = re.compile(
    r"^\s*(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})(?:\b|$)"
)
REVIEW_DURATION_MINUTES = 24 * 60


def display_value(value: Any) -> str:
    """Render a value safely for the workbook and text report."""
    if pd.isna(value):
        return "<missing>"
    return str(value)


def read_dataset(name: str, filename: str) -> pd.DataFrame:
    """Read a CSV without changing it, retrying legacy Windows encodings."""
    path = RAW_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Required source file not found: {path}")
    try:
        return pd.read_csv(path, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="cp1252")


def parse_datetimes(values: pd.Series) -> pd.Series:
    """Parse mixed timestamp formats while preserving unparseable values as NaT."""
    return pd.to_datetime(values, format="mixed", errors="coerce")


def blank_frame(columns: list[str]) -> pd.DataFrame:
    return pd.DataFrame(columns=columns)


def add_issue(
    records: list[dict[str, Any]],
    dataset: str,
    column: str,
    check: str,
    count: int,
    assessment: str,
) -> None:
    records.append(
        {
            "Dataset": dataset,
            "Column": column,
            "Check": check,
            "Count": int(count),
            "Assessment": assessment,
        }
    )


def audit_dataset(
    name: str,
    frame: pd.DataFrame,
    primary_key: str,
    overview: list[dict[str, Any]],
    missing: list[dict[str, Any]],
    duplicates: list[dict[str, Any]],
    data_types: list[dict[str, Any]],
    unique_counts: list[dict[str, Any]],
    potential_invalid: list[dict[str, Any]],
) -> None:
    row_count, column_count = frame.shape
    exact_duplicate_rows = int(frame.duplicated().sum())
    has_key = primary_key in frame.columns
    if has_key:
        key_values = frame[primary_key]
        missing_key_count = int(key_values.isna().sum())
        duplicate_key_rows = int(key_values.duplicated(keep=False).sum())
        duplicate_key_values = int(
            key_values[key_values.duplicated(keep=False)].nunique(dropna=True)
        )
        key_is_unique = missing_key_count == 0 and duplicate_key_rows == 0
    else:
        missing_key_count = None
        duplicate_key_rows = None
        duplicate_key_values = None
        key_is_unique = False

    overview.append(
        {
            "Dataset": name,
            "Source file": DATASETS[name][0],
            "Rows": row_count,
            "Columns": column_count,
            "Column names": ", ".join(map(str, frame.columns)),
            "Primary key": primary_key,
            "Primary key column present": has_key,
            "Missing primary key values": missing_key_count,
            "Duplicate primary key values": duplicate_key_values,
            "Rows with duplicate primary key": duplicate_key_rows,
            "Primary key unique": key_is_unique,
            "Exact duplicate rows": exact_duplicate_rows,
        }
    )
    duplicates.append(
        {
            "Dataset": name,
            "Exact duplicate rows (additional copies)": exact_duplicate_rows,
            "Primary key": primary_key,
            "Primary key column present": has_key,
            "Missing primary key values": missing_key_count,
            "Distinct duplicate primary key values": duplicate_key_values,
            "Rows with duplicate primary key": duplicate_key_rows,
            "Primary key unique": key_is_unique,
        }
    )

    for column in frame.columns:
        series = frame[column]
        missing_count = int(series.isna().sum())
        missing.append(
            {
                "Dataset": name,
                "Column": column,
                "Missing values": missing_count,
                "Missing percentage": (
                    (missing_count / row_count * 100) if row_count else 0.0
                ),
            }
        )
        data_types.append(
            {
                "Dataset": name,
                "Column": column,
                "Data type": str(series.dtype),
                "Non-missing values": int(series.notna().sum()),
            }
        )
        unique_counts.append(
            {
                "Dataset": name,
                "Column": column,
                "Unique non-missing values": int(series.nunique(dropna=True)),
            }
        )
        if pd.api.types.is_object_dtype(series.dtype) or pd.api.types.is_string_dtype(
            series.dtype
        ):
            text = series.dropna().astype(str)
            whitespace_only = int(text.str.strip().eq("").sum())
            padded = int(text.ne(text.str.strip()).sum())
            add_issue(
                potential_invalid,
                name,
                str(column),
                "Whitespace-only values",
                whitespace_only,
                "Review separately from true missing values.",
            )
            add_issue(
                potential_invalid,
                name,
                str(column),
                "Leading/trailing whitespace",
                padded,
                "Potential formatting inconsistency; preserve until reviewed.",
            )

    if "Orders" == name:
        if "status" in frame.columns:
            status = frame["status"].astype("string").str.strip().str.casefold()
            invalid_statuses = int(
                (status.notna() & ~status.isin(EXPECTED_STATUS)).sum()
            )
            add_issue(
                potential_invalid,
                name,
                "status",
                "Outside expected Delivered/Cancelled domain",
                invalid_statuses,
                "Review unexpected labels; do not silently recode.",
            )
        numeric_checks = {
            "promised_minutes": (lambda values: values.le(0), "Must be positive"),
            "items_count": (lambda values: values.lt(1), "Must be at least one"),
            "order_value": (lambda values: values.lt(0), "Negative amount"),
            "discount": (lambda values: values.lt(0), "Negative amount"),
            "delivery_fee": (lambda values: values.lt(0), "Negative amount"),
            "rating": (
                lambda values: values.notna() & (values.lt(1) | values.gt(5)),
                "Outside the 1–5 rating range",
            ),
        }
        for column, (check, label) in numeric_checks.items():
            if column in frame.columns:
                values = pd.to_numeric(frame[column], errors="coerce")
                parse_failures = int(
                    (frame[column].notna() & values.isna()).sum()
                )
                add_issue(
                    potential_invalid,
                    name,
                    column,
                    "Non-empty values not parseable as numeric",
                    parse_failures,
                    "Review source values; no coercion or replacement is written.",
                )
                count = int(check(values).sum())
                add_issue(
                    potential_invalid,
                    name,
                    column,
                    label,
                    count,
                    "Potential domain violation; inspect source before any correction.",
                )
        if {"discount", "order_value"}.issubset(frame.columns):
            discount = pd.to_numeric(frame["discount"], errors="coerce")
            value = pd.to_numeric(frame["order_value"], errors="coerce")
            count = int((discount.notna() & value.notna() & discount.gt(value)).sum())
            add_issue(
                potential_invalid,
                name,
                "discount",
                "Discount exceeds order value",
                count,
                "Review only; promo rules may explain some cases.",
            )
    if name == "Restaurants" and "is_cloud_kitchen" in frame.columns:
        value = frame["is_cloud_kitchen"].astype("string").str.strip().str.casefold()
        count = int((value.notna() & ~value.isin({"yes", "no"})).sum())
        add_issue(
            potential_invalid,
            name,
            "is_cloud_kitchen",
            "Outside expected Yes/No domain",
            count,
            "Review unexpected labels; do not silently recode.",
        )
    for column in frame.columns:
        if str(column).casefold().endswith("_date"):
            parsed = parse_datetimes(frame[column])
            failed = int((frame[column].notna() & parsed.isna()).sum())
            add_issue(
                potential_invalid,
                name,
                str(column),
                "Non-empty values not parseable as dates",
                failed,
                "Review original date text; no replacement is made.",
            )


def write_workbook(sheets: dict[str, pd.DataFrame], path: Path) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=sheet_name, index=False)
        for worksheet in writer.book.worksheets:
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            worksheet.row_dimensions[1].height = 30
            for cell in worksheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1F4E78")
                cell.alignment = Alignment(wrap_text=True, vertical="center")
            for column_cells in worksheet.columns:
                values = [str(cell.value or "") for cell in column_cells[:200]]
                width = min(max(max((len(value) for value in values), default=8) + 2, 10), 55)
                worksheet.column_dimensions[column_cells[0].column_letter].width = width
            header_values = [cell.value for cell in worksheet[1]]
            if "Missing percentage" in header_values:
                column_index = header_values.index("Missing percentage") + 1
                for cell in worksheet.iter_cols(
                    min_col=column_index, max_col=column_index, min_row=2
                ):
                    for value_cell in cell:
                        value_cell.number_format = '0.00"%"'


def write_report(
    path: Path,
    frames: dict[str, pd.DataFrame],
    overview: pd.DataFrame,
    missing: pd.DataFrame,
    duplicates: pd.DataFrame,
    invalid: pd.DataFrame,
    timestamp_issues: pd.DataFrame,
    foreign_keys: pd.DataFrame,
    status_counts: pd.DataFrame,
    cancel_counts: pd.DataFrame,
    rider_assignments: pd.DataFrame,
    errors: list[str],
) -> None:
    lines: list[str] = [
        "QUICKBITE — DAY 1 DATA AUDIT",
        "LogicByte Data Analytics Internship — Batch 011",
        f"Generated: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"Project folder: {PROJECT_DIR}",
        "",
        "SCOPE AND PRESERVATION",
        "This report documents a read-only audit of the four supplied CSV files. "
        "The audit script does not edit source data, delete records, impute values, "
        "or create cleaning-derived fields. Original source columns are retained.",
        "",
        "DATASET DESCRIPTIONS AND SHAPES",
    ]
    for dataset, (filename, _) in DATASETS.items():
        row = overview.loc[overview["Dataset"].eq(dataset)]
        if row.empty:
            lines.append(f"- {dataset} ({filename}): not available.")
            continue
        info = row.iloc[0]
        lines.append(
            f"- {dataset} ({filename}): {DESCRIPTIONS[dataset]} "
            f"{int(info['Rows']):,} rows × {int(info['Columns']):,} columns."
        )
        lines.append(f"  Columns: {info['Column names']}")
    lines.extend(["", "DATA-QUALITY FINDINGS"])
    if not duplicates.empty:
        lines.append("Duplicate and primary-key checks:")
        for _, row in duplicates.iterrows():
            lines.append(
                f"- {row['Dataset']}: {row['Exact duplicate rows (additional copies)']} "
                f"exact duplicate row(s); primary key {row['Primary key']!r} is "
                f"{'unique' if row['Primary key unique'] else 'not verified unique'}; "
                f"duplicate key values={row['Distinct duplicate primary key values']}, "
                f"missing key values={row['Missing primary key values']}."
            )

    nonzero_missing = missing.loc[missing["Missing values"].gt(0)]
    lines.append("")
    lines.append("Missing values (only columns with at least one missing value):")
    if nonzero_missing.empty:
        lines.append("- No missing values were detected.")
    else:
        for _, row in nonzero_missing.iterrows():
            lines.append(
                f"- {row['Dataset']}.{row['Column']}: {int(row['Missing values']):,} "
                f"({row['Missing percentage']:.2f}%)."
            )
    lines.extend(
        [
            "Interpretation: the project brief/schema states delivered_time is NULL "
            "for cancelled orders, rider_id may be NULL when no rider was assigned, "
            "and rating may be NULL when no rating was supplied. These are not "
            "automatically classified as errors. Other missingness requires "
            "field-level business confirmation.",
        ]
    )
    if not status_counts.empty:
        lines.extend(["", "Order status distribution:"])
        for _, row in status_counts.iterrows():
            lines.append(f"- {row['Status']}: {int(row['Count']):,}")
    if not cancel_counts.empty:
        lines.extend(
            ["", "Cancellation reason distribution among Cancelled orders (including missing):"]
        )
        for _, row in cancel_counts.iterrows():
            lines.append(f"- {row['Cancellation reason']}: {int(row['Count']):,}")

    lines.extend(["", "TIMESTAMP AND DURATION INVESTIGATION"])
    if timestamp_issues.empty:
        lines.append("- Orders timestamp fields were not available for assessment.")
    else:
        for _, row in timestamp_issues.iterrows():
            lines.append(f"- {row['Issue']}: {int(row['Count']):,}")
    lines.append(
        f"- Review-only long-duration flag: durations above "
        f"{REVIEW_DURATION_MINUTES:,} minutes (24 hours); this is a screening "
        "threshold, not an automatic invalidation or exclusion rule."
    )

    lines.extend(["", "FOREIGN-KEY VALIDATION"])
    if foreign_keys.empty:
        lines.append("- Foreign keys could not be assessed.")
    else:
        for _, row in foreign_keys.iterrows():
            lines.append(
                f"- {row['Field']}: {row['Assessment']}; "
                f"missing source values={row['Missing source values']}, "
                f"unmatched non-missing values={row['Unmatched non-missing values']}."
            )
    if not rider_assignments.empty:
        lines.append("Missing rider assignments by order status:")
        for _, row in rider_assignments.iterrows():
            lines.append(f"- {row['Status']}: {int(row['Orders without rider']):,}")
        lines.append(
            "Missing rider IDs are retained and reported, not automatically treated "
            "as errors: the supplied schema explicitly allows NULL when no rider "
            "was assigned."
        )

    lines.extend(["", "POTENTIAL INVALID VALUES"])
    nonzero_invalid = invalid.loc[invalid["Count"].gt(0)] if not invalid.empty else invalid
    if nonzero_invalid.empty:
        lines.append("- No values were flagged by the implemented domain checks.")
    else:
        for _, row in nonzero_invalid.iterrows():
            lines.append(
                f"- {row['Dataset']}.{row['Column']} — {row['Check']}: "
                f"{int(row['Count']):,}; {row['Assessment']}"
            )

    lines.extend(
        [
            "",
            "RECOMMENDED CLEANING DECISIONS (FOR A LATER CLEANING PHASE)",
            "1. Keep immutable copies of the original files and make all future "
            "changes in separate working/output files.",
            "2. Do not remove rows or replace missing values based solely on this "
            "audit. Investigate flagged duplicate keys and unmatched references "
            "against an authoritative source.",
            "3. Preserve missing delivered_time on cancelled orders and missing "
            "rider_id for genuinely unassigned orders. Do not fabricate timestamps, "
            "riders, durations, ratings, or other values.",
            "4. For delivered orders, calculate delivery duration only when both "
            "timestamps parse and the delivered timestamp is not earlier than the "
            "order timestamp; keep unmeasurable cases NULL.",
            "5. Review negative/zero/over-24-hour durations and domain violations "
            "with the data owner before choosing any exclusion or correction rule. "
            "The 24-hour flag is for review only.",
            "6. Retain all original source columns. Any standardization or derived "
            "fields belong in a separate later-stage working copy.",
            "",
            "LIMITATIONS",
            "- This is a Day 1 audit only; no cleaning, operational charts, "
            "PivotTables, cohort analysis, or SQL analytics were performed.",
            "- Missing values are not automatically errors; their precise cause "
            "cannot be established from the CSVs alone.",
            "- Timestamp parsing uses the text values as supplied. No timezone or "
            "locale convention was provided for interpreting ambiguous numeric "
            "date strings.",
            "- The 24-hour delivery-duration threshold is an explicit review "
            "screening rule, not a business policy.",
        ]
    )
    if errors:
        lines.extend(["", "INPUT / PROCESSING WARNINGS"])
        lines.extend(f"- {message}" for message in errors)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    frames: dict[str, pd.DataFrame] = {}
    overview_rows: list[dict[str, Any]] = []
    missing_rows: list[dict[str, Any]] = []
    duplicate_rows: list[dict[str, Any]] = []
    dtype_rows: list[dict[str, Any]] = []
    unique_rows: list[dict[str, Any]] = []
    invalid_rows: list[dict[str, Any]] = []
    timestamp_rows: list[dict[str, Any]] = []
    foreign_key_rows: list[dict[str, Any]] = []
    status_rows: list[dict[str, Any]] = []
    cancellation_rows: list[dict[str, Any]] = []
    rider_assignment_rows: list[dict[str, Any]] = []

    for dataset, (filename, primary_key) in DATASETS.items():
        try:
            frame = read_dataset(dataset, filename)
        except (FileNotFoundError, OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
            message = f"{dataset}: {exc}"
            errors.append(message)
            overview_rows.append(
                {
                    "Dataset": dataset,
                    "Source file": filename,
                    "Rows": None,
                    "Columns": None,
                    "Column names": "",
                    "Primary key": primary_key,
                    "Primary key column present": False,
                    "Missing primary key values": None,
                    "Duplicate primary key values": None,
                    "Rows with duplicate primary key": None,
                    "Primary key unique": False,
                    "Exact duplicate rows": None,
                }
            )
            continue

        frames[dataset] = frame
        audit_dataset(
            dataset,
            frame,
            primary_key,
            overview_rows,
            missing_rows,
            duplicate_rows,
            dtype_rows,
            unique_rows,
            invalid_rows,
        )

    orders = frames.get("Orders")
    if orders is not None:
        parsed: dict[str, pd.Series] = {}
        for column in ("order_time", "delivered_time"):
            if column not in orders.columns:
                add_issue(
                    invalid_rows,
                    "Orders",
                    column,
                    "Expected timestamp column missing",
                    1,
                    "Timestamp investigation unavailable until the source schema is confirmed.",
                )
                continue
            raw = orders[column]
            parsed[column] = parse_datetimes(raw)
            failed = int((raw.notna() & parsed[column].isna()).sum())
            add_issue(
                invalid_rows,
                "Orders",
                column,
                "Non-empty values not parseable as datetime",
                failed,
                "Retain source value and flag; no timestamp is fabricated.",
            )
            ambiguous = 0
            for value in raw.dropna().astype(str):
                match = AMBIGUOUS_NUMERIC_DATE.match(value)
                if match and int(match.group(1)) <= 12 and int(match.group(2)) <= 12:
                    ambiguous += 1
            timestamp_rows.extend(
                [
                    {
                        "Issue": f"{column}: missing source values",
                        "Count": int(raw.isna().sum()),
                        "Interpretation": "Reported as missing; meaning depends on order status and business context.",
                    },
                    {
                        "Issue": f"{column}: failed non-empty datetime conversions",
                        "Count": failed,
                        "Interpretation": "Non-empty source strings parsed to NaT; do not invent replacements.",
                    },
                    {
                        "Issue": f"{column}: potentially ambiguous numeric date strings",
                        "Count": ambiguous,
                        "Interpretation": "Slash-delimited dates with both day/month components <= 12 need locale confirmation.",
                    },
                ]
            )

        status_series = orders["status"] if "status" in orders.columns else pd.Series(index=orders.index, dtype="object")
        status_norm = status_series.astype("string").str.strip().str.casefold()
        delivered_mask = status_norm.eq("delivered").fillna(False)
        cancelled_mask = status_norm.eq("cancelled").fillna(False)
        if "status" in orders.columns:
            value_counts = status_series.astype("object").where(status_series.notna(), "<missing>").value_counts(dropna=False)
            status_rows.extend(
                {"Status": display_value(value), "Count": int(count)}
                for value, count in value_counts.items()
            )
            if "cancel_reason" in orders.columns:
                reasons = orders.loc[cancelled_mask, "cancel_reason"]
                reason_counts = (
                    reasons.astype("object")
                    .where(reasons.notna(), "<missing>")
                    .value_counts(dropna=False)
                )
                cancellation_rows.extend(
                    {"Cancellation reason": display_value(value), "Count": int(count)}
                    for value, count in reason_counts.items()
                )
        missing_rider = (
            orders["rider_id"].isna()
            if "rider_id" in orders.columns
            else pd.Series(False, index=orders.index)
        )
        assignment_status = status_series.astype("object").where(
            status_series.notna(), "<missing>"
        )
        for label, indices in assignment_status.groupby(assignment_status, dropna=False).groups.items():
            count = int(missing_rider.loc[list(indices)].sum())
            rider_assignment_rows.append(
                {"Status": display_value(label), "Orders without rider": count}
            )
        rider_assignment_rows.append(
            {
                "Status": "Delivered (normalized status)",
                "Orders without rider": int((delivered_mask & missing_rider).sum()),
            }
        )
        rider_assignment_rows.append(
            {
                "Status": "Cancelled (normalized status)",
                "Orders without rider": int((cancelled_mask & missing_rider).sum()),
            }
        )

        if {"order_time", "delivered_time"}.issubset(parsed):
            order_time = parsed["order_time"]
            delivered_time = parsed["delivered_time"]
            duration = (delivered_time - order_time).dt.total_seconds() / 60
            delivered_missing = delivered_mask & delivered_time.isna()
            earlier = delivered_mask & order_time.notna() & delivered_time.notna() & delivered_time.lt(order_time)
            negative = duration.lt(0).fillna(False)
            zero = duration.eq(0).fillna(False)
            long_duration = duration.gt(REVIEW_DURATION_MINUTES).fillna(False)
            non_delivered_has_delivery = (~delivered_mask) & delivered_time.notna()
            timestamp_rows.extend(
                [
                    {
                        "Issue": "Delivered orders with missing/unparseable delivered_time",
                        "Count": int(delivered_missing.sum()),
                        "Interpretation": "Delivery duration cannot be measured; preserve as missing.",
                    },
                    {
                        "Issue": "Delivered orders with delivered_time earlier than order_time",
                        "Count": int(earlier.sum()),
                        "Interpretation": "Chronology conflict; do not calculate a valid delivery duration.",
                    },
                    {
                        "Issue": "Rows with negative parsed delivery duration",
                        "Count": int(negative.sum()),
                        "Interpretation": "Chronology conflict, regardless of status.",
                    },
                    {
                        "Issue": "Rows with zero parsed delivery duration",
                        "Count": int(zero.sum()),
                        "Interpretation": "Potentially suspicious; review source precision and business rules.",
                    },
                    {
                        "Issue": "Delivered orders with duration over 24 hours (review only)",
                        "Count": int((delivered_mask & long_duration).sum()),
                        "Interpretation": "Screening flag only; not automatically invalid or excluded.",
                    },
                    {
                        "Issue": "Non-delivered orders with a parsed delivered_time",
                        "Count": int(non_delivered_has_delivery.sum()),
                        "Interpretation": "Status/timestamp combination requires review.",
                    },
                ]
            )
            add_issue(
                invalid_rows,
                "Orders",
                "delivered_time",
                "Delivered rows missing or unparsable delivered_time",
                int(delivered_missing.sum()),
                "Delivery duration is not measurable; retain NULL.",
            )
            add_issue(
                invalid_rows,
                "Orders",
                "delivered_time",
                "Delivered timestamp earlier than order timestamp",
                int(earlier.sum()),
                "Chronology issue; retain and flag for review.",
            )

    foreign_key_specs = [
        ("customer_id", "Customers"),
        ("restaurant_id", "Restaurants"),
        ("rider_id", "Riders"),
    ]
    if orders is not None:
        for field, master_name in foreign_key_specs:
            if field not in orders.columns:
                foreign_key_rows.append(
                    {
                        "Field": field,
                        "Reference dataset": master_name,
                        "Orders checked": len(orders),
                        "Missing source values": None,
                        "Unmatched non-missing values": None,
                        "Examples of unmatched values": "",
                        "Assessment": "Not assessed: source column missing",
                    }
                )
                continue
            master = frames.get(master_name)
            master_key = DATASETS[master_name][1]
            if master is None or master_key not in master.columns:
                foreign_key_rows.append(
                    {
                        "Field": field,
                        "Reference dataset": master_name,
                        "Orders checked": len(orders),
                        "Missing source values": int(orders[field].isna().sum()),
                        "Unmatched non-missing values": None,
                        "Examples of unmatched values": "",
                        "Assessment": "Not assessed: reference dataset/key unavailable",
                    }
                )
                continue
            source_values = orders[field]
            master_values = set(
                frames[master_name][master_key].dropna().astype(str).str.strip()
            )
            source_text = source_values.astype("string").str.strip()
            nonmissing = source_values.notna()
            matched = source_text.isin(master_values)
            unmatched = nonmissing & ~matched
            examples = (
                source_values[unmatched].astype(str).drop_duplicates().head(10).tolist()
            )
            missing_count = int((~nonmissing).sum())
            unmatched_count = int(unmatched.sum())
            if field == "rider_id":
                assessment = (
                    f"{unmatched_count} unmatched value(s); NULL assignments are "
                    "reported separately and may be legitimate."
                )
            else:
                assessment = (
                    "All present values matched."
                    if unmatched_count == 0
                    else f"{unmatched_count} present value(s) did not match."
                )
            foreign_key_rows.append(
                {
                    "Field": field,
                    "Reference dataset": master_name,
                    "Orders checked": len(orders),
                    "Missing source values": missing_count,
                    "Unmatched non-missing values": unmatched_count,
                    "Examples of unmatched values": ", ".join(examples),
                    "Assessment": assessment,
                }
            )

    overview_df = pd.DataFrame(overview_rows)
    missing_df = pd.DataFrame(
        missing_rows,
        columns=["Dataset", "Column", "Missing values", "Missing percentage"],
    )
    duplicate_df = pd.DataFrame(duplicate_rows)
    dtype_df = pd.DataFrame(
        dtype_rows,
        columns=["Dataset", "Column", "Data type", "Non-missing values"],
    )
    unique_df = pd.DataFrame(
        unique_rows,
        columns=["Dataset", "Column", "Unique non-missing values"],
    )
    invalid_df = pd.DataFrame(
        invalid_rows,
        columns=["Dataset", "Column", "Check", "Count", "Assessment"],
    )
    timestamp_df = pd.DataFrame(
        timestamp_rows, columns=["Issue", "Count", "Interpretation"]
    )
    foreign_key_df = pd.DataFrame(
        foreign_key_rows,
        columns=[
            "Field",
            "Reference dataset",
            "Orders checked",
            "Missing source values",
            "Unmatched non-missing values",
            "Examples of unmatched values",
            "Assessment",
        ],
    )
    status_df = pd.DataFrame(status_rows, columns=["Status", "Count"])
    cancellation_df = pd.DataFrame(
        cancellation_rows, columns=["Cancellation reason", "Count"]
    )
    rider_assignments_df = pd.DataFrame(
        rider_assignment_rows, columns=["Status", "Orders without rider"]
    )
    decisions_df = pd.DataFrame(
        [
            ("Source preservation", "Read-only audit; source CSVs were not edited or overwritten."),
            ("Row handling", "No records are deleted during Day 1."),
            ("Missing values", "No missing values are imputed; meanings are described only where supported by the project brief/schema."),
            ("Datetime handling", "Parse failures and chronology conflicts are flagged; no timestamps or durations are fabricated."),
            ("Rider assignment", "Missing rider IDs are counted by status and retained; a missing assignment can be legitimate."),
            ("Long durations", "Durations over 24 hours are review flags only, not automatic exclusions."),
            ("Foreign keys", "Missing references and unmatched non-missing IDs are reported separately."),
            ("Next phase", "Any standardization, correction, derived field, or exclusion requires an explicit documented rule."),
        ],
        columns=["Decision area", "Day 1 treatment"],
    )

    sheets = {
        "Dataset Overview": overview_df,
        "Missing Values": missing_df,
        "Duplicate Checks": duplicate_df,
        "Data Types": dtype_df,
        "Unique Value Counts": unique_df,
        "Potential Invalid Values": invalid_df,
        "Order Status": status_df,
        "Cancellation Reasons": cancellation_df,
        "Timestamp Issues": timestamp_df,
        "Foreign Key Validation": foreign_key_df,
        "Audit Decisions": decisions_df,
    }
    workbook_path = REPORT_DIR / "QuickBite_Audit_Summary.xlsx"
    report_path = REPORT_DIR / "QuickBite_Day1_Audit_Report.txt"
    write_workbook(sheets, workbook_path)
    write_report(
        report_path,
        frames,
        overview_df,
        missing_df,
        duplicate_df,
        invalid_df,
        timestamp_df,
        foreign_key_df,
        status_df,
        cancellation_df,
        rider_assignments_df,
        errors,
    )

    print(f"Project: {PROJECT_DIR}")
    for dataset, (filename, _) in DATASETS.items():
        if dataset in frames:
            print(f"Read {dataset}: {len(frames[dataset]):,} rows × {len(frames[dataset].columns):,} columns ({filename})")
    print(f"Excel audit summary: {workbook_path}")
    print(f"Text audit report: {report_path}")
    for message in errors:
        print(f"ERROR: {message}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
