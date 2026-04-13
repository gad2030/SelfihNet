from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class Device(BaseModel):
    id: int
    ip: str
    mac: str = ""
    name: str = ""
    status: str = "unknown"  # up/down/seen/unknown/imported
    last_seen: Optional[datetime] = None
    is_spoofed: bool = False
    created_at: datetime
    updated_at: datetime


class DeviceCreate(BaseModel):
    ip: str
    mac: str = ""
    name: str = ""
    status: str = "unknown"
    last_seen: Optional[datetime] = None
    is_spoofed: bool = False


class DeviceUpdate(BaseModel):
    mac: Optional[str] = None
    name: Optional[str] = None
    status: Optional[str] = None
    last_seen: Optional[datetime] = None
    is_spoofed: Optional[bool] = None

