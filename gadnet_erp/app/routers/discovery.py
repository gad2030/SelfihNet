from __future__ import annotations

import threading

from fastapi import APIRouter

from ..discovery import run_scan


router = APIRouter()


_scan_lock = threading.Lock()
_scan_state: dict = {"running": False, "last_result": None}


@router.get("/discovery/state")
def discovery_state() -> dict:
    with _scan_lock:
        return dict(_scan_state)


@router.post("/discovery/scan")
def discovery_scan(local_ip: str | None = None, async_run: bool = True) -> dict:
    """
    Safe scan: ping sweep for local /24, then read local ARP table.
    """
    with _scan_lock:
        if _scan_state["running"]:
            return {"started": False, "reason": "scan already running"}
        _scan_state["running"] = True

    def _run():
        try:
            result = run_scan(local_ip)
            with _scan_lock:
                _scan_state["last_result"] = result
        finally:
            with _scan_lock:
                _scan_state["running"] = False

    if async_run:
        t = threading.Thread(target=_run, daemon=True)
        t.start()
        return {"started": True, "async": True}

    _run()
    with _scan_lock:
        return {"started": True, "async": False, "result": _scan_state["last_result"]}

