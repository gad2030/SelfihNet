from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Iterator


def db_path() -> Path:
    env = os.environ.get("GADNET_ERP_DB")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[1] / "gadnet_erp.sqlite"


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(str(db_path()))
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    with connect() as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS devices (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ip TEXT NOT NULL UNIQUE,
              mac TEXT NOT NULL DEFAULT '',
              name TEXT NOT NULL DEFAULT '',
              status TEXT NOT NULL DEFAULT 'unknown',
              last_seen TEXT NULL,
              is_spoofed INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            """
        )
        con.execute("CREATE INDEX IF NOT EXISTS idx_devices_ip ON devices(ip);")
        con.execute("CREATE INDEX IF NOT EXISTS idx_devices_mac ON devices(mac);")
        con.execute("CREATE INDEX IF NOT EXISTS idx_devices_name ON devices(name);")
        con.execute("CREATE INDEX IF NOT EXISTS idx_devices_status ON devices(status);")
        
        # Migration: Add is_spoofed if it doesn't exist (for existing databases)
        try:
            con.execute("ALTER TABLE devices ADD COLUMN is_spoofed INTEGER NOT NULL DEFAULT 0;")
        except sqlite3.OperationalError:
            pass # Column already exists
        
        # Cleanup network noise (broadcast/multicast)
        con.execute("DELETE FROM devices WHERE ip LIKE '224.%' OR ip LIKE '%.255' OR ip = '255.255.255.255' OR ip = '127.0.0.1'")


def iter_rows(cur: sqlite3.Cursor) -> Iterator[sqlite3.Row]:
    for row in cur.fetchall():
        yield row

