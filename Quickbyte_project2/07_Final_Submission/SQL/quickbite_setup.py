from pathlib import Path
import csv
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "05_SQL"
DATA_DIR = ROOT / "01_Raw_Data"
CLEAN_DIR = ROOT / "02_Cleaned_Data"
RESULT_DIR = SQL_DIR / "SQL_Results"

DB_PATH = SQL_DIR / "quickbite.db"
SCHEMA_PATH = SQL_DIR / "p2_schema.sql"

IMPORTS = {
    "customers": DATA_DIR / "p2_customers.csv",
    "restaurants": DATA_DIR / "p2_restaurants.csv",
    "riders": DATA_DIR / "p2_riders.csv",
    "orders": CLEAN_DIR / "QuickBite_Orders_Clean.csv",
}

EXPECTED_COUNTS = {
    "customers": 3200,
    "restaurants": 180,
    "riders": 220,
    "orders": 14673,
}


def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames:
            raise ValueError(f"Missing CSV headers: {path}")
        columns = reader.fieldnames
        rows = [
            {key: (value if value != "" else None)
             for key, value in row.items()}
            for row in reader
        ]
    return columns, rows


def main():
    RESULT_DIR.mkdir(parents=True, exist_ok=True)

    if DB_PATH.exists():
        raise FileExistsError(
            f"Database already exists; refusing to overwrite: {DB_PATH}"
        )

    if not SCHEMA_PATH.is_file():
        raise FileNotFoundError(SCHEMA_PATH)

    for path in IMPORTS.values():
        if not path.is_file():
            raise FileNotFoundError(path)

    print("=== QUICKBITE SQL DATABASE IMPORT ===")
    print("Database:", DB_PATH)

    connection = sqlite3.connect(DB_PATH)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        schema = SCHEMA_PATH.read_text(encoding="utf-8-sig")
        connection.executescript(schema)

        for table, path in IMPORTS.items():
            columns, rows = read_csv(path)

            if not rows:
                raise ValueError(f"No data rows in {path}")

            column_sql = ", ".join(f'"{c}"' for c in columns)
            placeholders = ", ".join("?" for _ in columns)
            insert_sql = (
                f'INSERT INTO "{table}" ({column_sql}) '
                f'VALUES ({placeholders})'
            )

            connection.executemany(
                insert_sql,
                [[row[column] for column in columns] for row in rows]
            )
            connection.commit()

            actual = connection.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]

            expected = EXPECTED_COUNTS[table]
            print(f"{table}: {actual:,} rows (expected {expected:,})")

            if actual != expected:
                raise AssertionError(
                    f"{table}: expected {expected}, found {actual}"
                )

        checks = {}

        checks["orders"] = connection.execute(
            "SELECT COUNT(*) FROM orders"
        ).fetchone()[0]

        checks["unique_orders"] = connection.execute(
            "SELECT COUNT(DISTINCT order_id) FROM orders"
        ).fetchone()[0]

        checks["missing_riders"] = connection.execute(
            "SELECT COUNT(*) FROM orders WHERE rider_id IS NULL"
        ).fetchone()[0]

        checks["cancelled"] = connection.execute(
            "SELECT COUNT(*) FROM orders WHERE status = 'Cancelled'"
        ).fetchone()[0]

        checks["delivered"] = connection.execute(
            "SELECT COUNT(*) FROM orders WHERE status = 'Delivered'"
        ).fetchone()[0]

        checks["left_join_rows"] = connection.execute("""
            SELECT COUNT(*)
            FROM orders o
            LEFT JOIN customers c ON o.customer_id = c.customer_id
            LEFT JOIN restaurants r ON o.restaurant_id = r.restaurant_id
            LEFT JOIN riders d ON o.rider_id = d.rider_id
        """).fetchone()[0]

        checks["invalid_customers"] = connection.execute("""
            SELECT COUNT(*) FROM orders o
            LEFT JOIN customers c ON o.customer_id = c.customer_id
            WHERE c.customer_id IS NULL
        """).fetchone()[0]

        checks["invalid_restaurants"] = connection.execute("""
            SELECT COUNT(*) FROM orders o
            LEFT JOIN restaurants r ON o.restaurant_id = r.restaurant_id
            WHERE r.restaurant_id IS NULL
        """).fetchone()[0]

        checks["invalid_riders"] = connection.execute("""
            SELECT COUNT(*) FROM orders o
            LEFT JOIN riders d ON o.rider_id = d.rider_id
            WHERE o.rider_id IS NOT NULL AND d.rider_id IS NULL
        """).fetchone()[0]

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        print("\n=== DATABASE VALIDATION ===")
        for key, value in checks.items():
            print(f"{key}: {value:,}")

        print("SQLite integrity:", integrity)

        assert checks["orders"] == 14673
        assert checks["unique_orders"] == 14673
        assert checks["left_join_rows"] == 14673
        assert checks["missing_riders"] == 494
        assert checks["cancelled"] == 1237
        assert checks["delivered"] == 13436
        assert checks["invalid_customers"] == 0
        assert checks["invalid_restaurants"] == 0
        assert checks["invalid_riders"] == 0
        assert integrity == "ok"

        report = [
            "QUICKBITE DAY 5 - SQL DATABASE IMPORT REPORT",
            "=" * 52,
            f"Database: {DB_PATH.name}",
            "",
            "Imported table counts:",
        ]

        for table, expected in EXPECTED_COUNTS.items():
            report.append(f"{table}: {expected:,}")

        report += [
            "",
            "Validation results:",
            *[f"{key}: {value:,}" for key, value in checks.items()],
            f"SQLite integrity: {integrity}",
            "",
            "Result: ALL IMPORT AND VALIDATION CHECKS PASSED",
            "Blank CSV cells were imported as SQL NULL.",
            "LEFT JOIN retained every order without multiplying rows.",
        ]

        report_path = RESULT_DIR / "SQL_Import_Validation.txt"
        report_path.write_text(
            "\n".join(report) + "\n",
            encoding="utf-8"
        )

        print("\nSUCCESS: Database imported and validated.")
        print("Report:", report_path)

    finally:
        connection.close()


if __name__ == "__main__":
    main()
