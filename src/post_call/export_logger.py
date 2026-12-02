"""Call Summary and Lead Export Logger.
Outputs call logs and extracted metrics to CSV, Excel, or structured JSON.
"""

from __future__ import annotations
import csv
import json
from pathlib import Path
from typing import Dict, Any, List
from datetime import datetime


class ExportLogger:
    """Exports batch call results and transcripts for client reporting."""

    @classmethod
    def export_to_csv(
        cls, records: List[Dict[str, Any]], output_path: str = "data/lead_call_reports.csv"
    ) -> Path:
        """Appends or creates a CSV report of call results."""
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        file_exists = target.exists()

        fieldnames = [
            "lead_id",
            "campaign_id",
            "lead_name",
            "phone_number",
            "call_status",
            "qualification_result",
            "duration_sec",
            "booked_slot",
            "extracted_data",
            "call_time",
        ]

        with open(target, mode="a" if file_exists else "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            if not file_exists:
                writer.writeheader()

            for rec in records:
                writer.writerow({
                    "lead_id": rec.get("lead_id"),
                    "campaign_id": rec.get("campaign_id"),
                    "lead_name": rec.get("lead_name"),
                    "phone_number": rec.get("phone_number"),
                    "call_status": rec.get("call_status"),
                    "qualification_result": rec.get("qualification_result"),
                    "duration_sec": rec.get("duration_sec"),
                    "booked_slot": json.dumps(rec.get("booked_slot", {}), default=str),
                    "extracted_data": json.dumps(rec.get("extracted_data", {}), default=str),
                    "call_time": rec.get("call_time", datetime.now().isoformat()),
                })

        return target
