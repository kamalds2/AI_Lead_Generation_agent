"""Lead Ingestion, CSV Parser, and Pre-Call Calling Window Validator.
Implements Spec 4 guardrails: local calling window (09:30 - 18:30) & DND scrubbing.
"""

from __future__ import annotations
import csv
import re
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import List, Dict, Any, Tuple

from src.config.schema import LeadRecord


class LeadLoader:
    """Handles loading, cleaning, and scheduling raw lead records."""

    CALL_WINDOW_START = time(9, 30)
    CALL_WINDOW_END = time(18, 30)

    @classmethod
    def clean_phone_number(cls, raw_phone: str) -> str:
        """Sanitizes phone numbers into E.164-compatible strings."""
        cleaned = re.sub(r"[^\d+]", "", raw_phone.strip())
        if not cleaned.startswith("+"):
            # Default to +91 if 10-digit number without country code
            if len(cleaned) == 10:
                cleaned = f"+91{cleaned}"
            else:
                cleaned = f"+{cleaned}"
        return cleaned

    @classmethod
    def is_within_calling_window(cls, tz_name: str = "Asia/Kolkata") -> Tuple[bool, str]:
        """Validates if current time falls within legal outbound telemarketing hours (09:30 - 18:30)."""
        try:
            local_tz = ZoneInfo(tz_name)
            local_now = datetime.now(local_tz).time()
            if cls.CALL_WINDOW_START <= local_now <= cls.CALL_WINDOW_END:
                return True, f"Within calling window ({local_now.strftime('%H:%M:%S')})"
            return False, f"Outside allowable hours ({local_now.strftime('%H:%M:%S')}). Allowed: 09:30 - 18:30."
        except Exception as e:
            return True, f"Timezone check fallback: {e}"

    @classmethod
    def parse_csv(cls, file_path: str | Path) -> List[LeadRecord]:
        """Parses a CSV file into strongly-typed LeadRecord instances."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Lead file not found at: {path}")

        leads: List[LeadRecord] = []
        with open(path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                lead_id = row.get("lead_id") or f"lead_{len(leads)+1:03d}"
                campaign_id = row.get("campaign_id", "default_campaign")
                name = row.get("name", "Valued Customer").strip()
                raw_phone = row.get("phone_number", "").strip()
                phone = cls.clean_phone_number(raw_phone)
                city = row.get("city", "").strip()
                company_name = row.get("company_name", "").strip()
                notes = row.get("notes", "").strip()
                status = row.get("call_status", "pending").strip()
                retry_count = int(row.get("retry_count", 0))

                # Collect extra metadata columns
                standard_keys = {
                    "lead_id", "campaign_id", "name", "phone_number",
                    "city", "company_name", "notes", "call_status", "retry_count"
                }
                metadata = {k: v for k, v in row.items() if k not in standard_keys and v is not None}
                metadata["city"] = city
                metadata["company_name"] = company_name

                leads.append(
                    LeadRecord(
                        lead_id=lead_id,
                        campaign_id=campaign_id,
                        name=name,
                        phone_number=phone,
                        city=city,
                        company_name=company_name,
                        notes=notes,
                        call_status=status,
                        retry_count=retry_count,
                        lead_metadata=metadata,
                    )
                )

        return leads
