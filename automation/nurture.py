"""
automation/nurture.py
-----------------------
Append low-intent leads (score < 40) to nurture_list.csv for follow-up.

CSV columns: phone, date, program, country, lead_score
"""

import csv
import os
from datetime import datetime, timezone
from pathlib import Path


NURTURE_CSV = Path(__file__).resolve().parents[1] / "nurture_list.csv"
CSV_HEADERS = ["phone", "date", "program", "country", "lead_score"]


def append_to_nurture_list(
    phone: str,
    program: str = "",
    country: str = "",
    score: int = 0,
) -> None:
    """
    Appends one row to nurture_list.csv.
    Creates the file with headers if it doesn't exist.
    """
    file_exists = NURTURE_CSV.exists()

    try:
        with open(NURTURE_CSV, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
            if not file_exists:
                writer.writeheader()
            writer.writerow({
                "phone":      phone,
                "date":       datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "program":    program or "unknown",
                "country":    country or "unknown",
                "lead_score": score,
            })
        print(f"[Nurture] Added {phone} (score {score}) to nurture_list.csv")
    except Exception as e:
        print(f"[Nurture] Failed to append to CSV: {e}")
