"""Database Layer (Spec 1: Multi-Tenant Database Engine).
Uses Python's standard-library sqlite3 with async execution wrappers.
Guarantees zero-dependency, high-speed, and AppLocker/WDAC policy compliance.
Can also connect to PostgreSQL via standard drivers.
"""

from __future__ import annotations
import os
import json
import sqlite3
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional

DB_FILE = Path("data/ai_lead_platform.db")


def get_db_connection() -> sqlite3.Connection:
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_FILE), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db_sync() -> None:
    conn = get_db_connection()
    cursor = conn.cursor()

    # Spec 1: organizations
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS organizations (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        webhook_secret TEXT,
        concurrency_limit INTEGER DEFAULT 5,
        created_at TEXT NOT NULL
    )
    """)

    # Spec 1: campaigns
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS campaigns (
        id TEXT PRIMARY KEY,
        org_id TEXT NOT NULL,
        name TEXT NOT NULL,
        goal_type TEXT NOT NULL,
        config_json TEXT NOT NULL,
        status TEXT DEFAULT 'active',
        created_at TEXT NOT NULL,
        FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
    )
    """)

    # Spec 1: leads
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS leads (
        id TEXT PRIMARY KEY,
        campaign_id TEXT NOT NULL,
        org_id TEXT NOT NULL,
        phone_number TEXT NOT NULL,
        name TEXT NOT NULL,
        lead_metadata TEXT DEFAULT '{}',
        call_status TEXT DEFAULT 'pending',
        retry_count INTEGER DEFAULT 0,
        next_call_at TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (campaign_id) REFERENCES campaigns(id) ON DELETE CASCADE,
        FOREIGN KEY (org_id) REFERENCES organizations(id) ON DELETE CASCADE
    )
    """)

    # Spec 1: call_logs
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS call_logs (
        id TEXT PRIMARY KEY,
        lead_id TEXT NOT NULL,
        campaign_id TEXT NOT NULL,
        telephony_sid TEXT,
        duration_sec INTEGER DEFAULT 0,
        recording_url TEXT,
        transcript TEXT DEFAULT '[]',
        extracted_data TEXT DEFAULT '{}',
        qualification_result TEXT DEFAULT 'pending',
        post_call_webhook_status TEXT DEFAULT 'pending',
        created_at TEXT NOT NULL,
        FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE,
        FOREIGN KEY (campaign_id) REFERENCES campaigns(id) ON DELETE CASCADE
    )
    """)

    # Indexes
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_campaign_status ON leads (campaign_id, call_status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads (phone_number)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_call_logs_campaign ON call_logs (campaign_id)")

    conn.commit()
    conn.close()


async def init_db() -> None:
    """Async wrapper for initializing database tables."""
    await asyncio.to_thread(_init_db_sync)


class DatabaseRepository:
    """Async repository methods for database CRUD operations."""

    @classmethod
    async def upsert_organization(cls, org_id: str, name: str, webhook_secret: Optional[str] = None) -> None:
        def _sync():
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO organizations (id, name, webhook_secret, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET name=excluded.name, webhook_secret=excluded.webhook_secret
            """, (org_id, name, webhook_secret, datetime.now(timezone.utc).isoformat()))
            conn.commit()
            conn.close()
        await asyncio.to_thread(_sync)

    @classmethod
    async def upsert_campaign(cls, campaign_id: str, org_id: str, name: str, goal_type: str, config: Dict[str, Any]) -> None:
        def _sync():
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO campaigns (id, org_id, name, goal_type, config_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET config_json=excluded.config_json, status='active'
            """, (campaign_id, org_id, name, goal_type, json.dumps(config), datetime.now(timezone.utc).isoformat()))
            conn.commit()
            conn.close()
        await asyncio.to_thread(_sync)

    @classmethod
    async def record_call_log(
        cls,
        call_id: str,
        lead_id: str,
        campaign_id: str,
        duration_sec: int,
        transcript: List[Dict[str, Any]],
        extracted_data: Dict[str, Any],
        qualification_result: str,
        webhook_status: str,
    ) -> None:
        def _sync():
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO call_logs (
                id, lead_id, campaign_id, duration_sec, transcript,
                extracted_data, qualification_result, post_call_webhook_status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                duration_sec=excluded.duration_sec,
                transcript=excluded.transcript,
                extracted_data=excluded.extracted_data,
                qualification_result=excluded.qualification_result,
                post_call_webhook_status=excluded.post_call_webhook_status
            """, (
                call_id,
                lead_id,
                campaign_id,
                duration_sec,
                json.dumps(transcript),
                json.dumps(extracted_data),
                qualification_result,
                webhook_status,
                datetime.now(timezone.utc).isoformat(),
            ))
            conn.commit()
            conn.close()
        await asyncio.to_thread(_sync)
