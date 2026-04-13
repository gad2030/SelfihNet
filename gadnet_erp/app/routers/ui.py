from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from ..db import connect
from ..discovery import guess_local_ip
from .discovery import _scan_state, _scan_lock
from ..spoof import spoofer


router = APIRouter()
templates = Jinja2Templates(directory=str(__import__("pathlib").Path(__file__).resolve().parents[2] / "templates"))


@router.get("/ui/devices", response_class=HTMLResponse)
def ui_devices(request: Request) -> HTMLResponse:
    with connect() as con:
        devices = con.execute("SELECT * FROM devices ORDER BY ip").fetchall()
    
    with _scan_lock:
        scan_running = _scan_state["running"]

    return templates.TemplateResponse(
        request=request,
        name="devices.html",
        context={
            "devices": devices,
            "local_ip_guess": guess_local_ip(),
            "scan_running": scan_running,
            "spoofer_running": spoofer.running,
        },
    )

