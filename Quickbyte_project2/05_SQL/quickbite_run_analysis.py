from pathlib import Path
import csv
import re
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "05_SQL"
DB_PATH = SQL_DIR / "quickbite.db"
SQL_PATH = SQL_DIR / "quickbite_analysis.sql"
RESULT_DIR = SQL_DIR / "SQL_Results"

def main():
    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)
    if not SQL_PATH.is_file():
        raise FileNotFoundError(SQL_PATH)

    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    sql_text = SQL_PATH.read_text(encoding="utf-8-sig")

    parts = re.split(
        r"(?m)^-- QUERY: ([a-z0-9_]+)\s*$",
        sql_text
    )

    if len(parts) < 3 or len(parts) % 2 == 0:
        raise ValueError("SQL query markers are missing or incorrectly formatted.")

    connection = sqlite3.connect(
        f"{DB_PATH.resolve().as_uri()}?mode=ro",
        uri=True
    )

    report = [
        "QUICKBITE DAY 5 - SQL ANALYSIS RESULTS",
        "=" * 48,
        "Database opened in read-only mode.",
        ""
    ]

    try:
        for index in range(1, len(parts), 2):
            query_name = parts[index].strip()
            query = parts[index + 1].strip()

            if not query:
                raise ValueError(f"Empty SQL query: {query_name}")

            cursor = connection.execute(query)
            headers = [column[0] for column in cursor.description]
            rows = cursor.fetchall()

            if not rows:
                raise AssertionError(f"No results returned: {query_name}")

            output_path = RESULT_DIR / f"{query_name}.csv"

            with output_path.open(
                "w", newline="", encoding="utf-8-sig"
            ) as file:
                writer = csv.writer(file)
                writer.writerow(headers)
                writer.writerows(rows)

            report.append(f"{query_name}: {len(rows)} result rows")
            report.append(f"Output: {output_path.name}")
            print(f"PASS: {query_name} - {len(rows)} rows")

        report += [
            "",
            "All six SQL analysis queries executed successfully.",
            "Each result was exported to a separate CSV file.",
            "The source database was opened read-only."
        ]

        report_path = RESULT_DIR / "SQL_Analysis_Execution_Report.txt"
        report_path.write_text("\n".join(report) + "\n", encoding="utf-8")

        print("\nSUCCESS: All SQL analysis queries completed.")
        print("Results folder:", RESULT_DIR)
        print("Execution report:", report_path)

    finally:
        connection.close()

if __name__ == "__main__":
    main()
