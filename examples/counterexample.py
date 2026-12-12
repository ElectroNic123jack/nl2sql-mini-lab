"""Show how one extra item row reveals an incorrect order count. No dependencies."""

import sqlite3
from contextlib import closing
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "nl2sql_lab" / "data"
COUNTS = """
WITH paid AS (
    SELECT order_id FROM orders
    WHERE status = 'paid'
      AND order_date >= '2026-11-01' AND order_date < '2026-12-01'
)
SELECT COUNT(*), COUNT(DISTINCT order_id), (SELECT COUNT(*) FROM paid)
FROM paid JOIN order_items USING (order_id)
"""


def show_counts(db, label):
    rows, unique, paid = db.execute(COUNTS).fetchone()
    print(label, rows, unique, paid, rows == paid, sep=",")


def main():
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA foreign_keys = ON")
        for name in ("schema.sql", "seed.sql"):
            db.executescript((DATA / name).read_text(encoding="utf-8"))
        print("dataset,joined_rows,unique_orders,paid_orders,match")
        show_counts(db, "original")
        # Represent the two items as one bundle at the same total price.
        # Only the temporary fixture changes. This comparison is for order counts.
        db.execute("DELETE FROM order_items WHERE order_id = 'O8'")
        db.execute("""
            INSERT INTO order_items VALUES (8, 'O8', 'Phone A + B', 1, 180000, 0)
        """)
        show_counts(db, "merged_lines")


if __name__ == "__main__":
    main()
