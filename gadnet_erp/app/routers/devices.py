from __future__ import annotations

import csv
from datetime import datetime
from io import StringIO
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Response, UploadFile

from ..db import connect
from ..models import Device, DeviceCreate, DeviceUpdate


router = APIRouter()

def _row_to_device(row) -> Device:
    return Device(
        id=int(row["id"]),
        ip=row["ip"],
        mac=row["mac"],
        name=row["name"],
        status=row["status"],
        last_seen=datetime.fromisoformat(row["last_seen"]) if row["last_seen"] else None,
        is_spoofed=bool(row["is_spoofed"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
    )

@router.post("/devices/{device_id}/toggle-spoof", response_model=Device)
def toggle_spoof(device_id: int) -> Device:
    from ..spoof import spoofer
    with connect() as con:
        row = con.execute("SELECT * FROM devices WHERE id = ?", (int(device_id),)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Not found")
        
        new_state = 0 if row["is_spoofed"] else 1
        con.execute("UPDATE devices SET is_spoofed = ? WHERE id = ?", (new_state, int(device_id)))
        con.commit()
        
        # Sync spoofer
        targets = con.execute("SELECT ip, mac FROM devices WHERE is_spoofed = 1").fetchall()
        spoofer.update_targets([{"ip": r["ip"], "mac": r["mac"]} for r in targets])
        
        # Start if first target, stop if none? Actually simpler to keep running if started, or start on first.
        if new_state and not spoofer.running:
            spoofer.start()
        elif not targets and spoofer.running:
            spoofer.stop()

        row2 = con.execute("SELECT * FROM devices WHERE id = ?", (int(device_id),)).fetchone()
        return _row_to_device(row2)

@router.get("/devices", response_model=list[Device])
def list_devices(q: Optional[str] = None, limit: int = 500) -> list[Device]:
    like = f"%{q}%" if q else None
    with connect() as con:
        if like:
            cur = con.execute(
                "SELECT * FROM devices WHERE ip LIKE ? OR mac LIKE ? OR name LIKE ? ORDER BY ip LIMIT ?",
                (like, like, like, int(limit)),
            )
        else:
            cur = con.execute("SELECT * FROM devices ORDER BY ip LIMIT ?", (int(limit),))
        return [_row_to_device(r) for r in cur.fetchall()]


@router.post("/devices", response_model=Device, status_code=201)
def create_device(payload: DeviceCreate) -> Device:
    now = datetime.utcnow().isoformat()
    ip = payload.ip.strip()
    mac = (payload.mac or "").strip()
    name = (payload.name or "").strip()
    status = (payload.status or "unknown").strip()
    last_seen = payload.last_seen.isoformat() if payload.last_seen else None

    with connect() as con:
        try:
            con.execute(
                "INSERT INTO devices (ip, mac, name, status, last_seen, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ip, mac, name, status, last_seen, now, now),
            )
            con.commit()
        except Exception:
            raise HTTPException(status_code=409, detail="Device with this IP already exists")

        row = con.execute("SELECT * FROM devices WHERE ip = ?", (ip,)).fetchone()
        return _row_to_device(row)


@router.patch("/devices/{device_id}", response_model=Device)
def update_device(device_id: int, payload: DeviceUpdate) -> Device:
    with connect() as con:
        row = con.execute("SELECT * FROM devices WHERE id = ?", (int(device_id),)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Not found")
        now = datetime.utcnow().isoformat()
        mac = payload.mac.strip() if payload.mac is not None else row["mac"]
        name = payload.name.strip() if payload.name is not None else row["name"]
        status = payload.status.strip() if payload.status is not None else row["status"]
        last_seen = payload.last_seen.isoformat() if payload.last_seen is not None else row["last_seen"]
        con.execute(
            "UPDATE devices SET mac = ?, name = ?, status = ?, last_seen = ?, updated_at = ? WHERE id = ?",
            (mac, name, status, last_seen, now, int(device_id)),
        )
        con.commit()
        row2 = con.execute("SELECT * FROM devices WHERE id = ?", (int(device_id),)).fetchone()
        return _row_to_device(row2)


@router.delete("/devices/{device_id}", status_code=204)
def delete_device(device_id: int) -> Response:
    with connect() as con:
        row = con.execute("SELECT id FROM devices WHERE id = ?", (int(device_id),)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Not found")
        con.execute("DELETE FROM devices WHERE id = ?", (int(device_id),))
        con.commit()
        return Response(status_code=204)


@router.get("/devices.csv")
def export_devices_csv() -> Response:
    out = StringIO()
    w = csv.writer(out)
    w.writerow(["ip", "mac", "name", "status", "last_seen"])
    with connect() as con:
        for d in con.execute("SELECT ip, mac, name, status, last_seen FROM devices ORDER BY ip").fetchall():
            w.writerow([d["ip"], d["mac"], d["name"], d["status"], d["last_seen"] or ""])
    return Response(
        content=out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="devices.csv"'},
    )


@router.post("/devices.csv/import")
async def import_devices_csv(file: UploadFile = File(...)) -> dict:
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a .csv file")

    content = (await file.read()).decode("utf-8-sig", errors="ignore")
    rdr = csv.DictReader(StringIO(content))
    added = 0
    updated = 0
    skipped = 0

    with connect() as con:
        for row in rdr:
            if not row:
                continue
            ip = (row.get("ip") or row.get("IP") or "").strip()
            if not ip:
                skipped += 1
                continue
            mac = (row.get("mac") or row.get("MAC") or row.get("Mac") or "").strip()
            name = (row.get("name") or row.get("Name") or "").strip()
            status = (row.get("status") or row.get("Status") or "imported").strip()
            last_seen_raw = (row.get("last_seen") or row.get("lastSeen") or row.get("LastSeen") or "").strip()
            last_seen = ""
            if last_seen_raw:
                try:
                    last_seen = datetime.fromisoformat(last_seen_raw).isoformat()
                except Exception:
                    last_seen = ""

            now = datetime.utcnow().isoformat()
            existing = con.execute("SELECT id FROM devices WHERE ip = ?", (ip,)).fetchone()
            if existing:
                con.execute(
                    "UPDATE devices SET mac = ?, name = ?, status = ?, last_seen = ?, updated_at = ? WHERE ip = ?",
                    (mac, name, status, last_seen or None, now, ip),
                )
                updated += 1
            else:
                con.execute(
                    "INSERT INTO devices (ip, mac, name, status, last_seen, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (ip, mac, name, status, last_seen or None, now, now),
                )
                added += 1
        con.commit()

    return {"added": added, "updated": updated, "skipped": skipped}

