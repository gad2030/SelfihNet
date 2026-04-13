from __future__ import annotations

from fastapi import FastAPI

from .api import api_router
from .db import init_db, connect
from .routers import ws
from .spoof import spoofer


app = FastAPI(title="Gadnet ERP", version="0.1.0")


@app.on_event("startup")
def _startup() -> None:
    init_db()
    
    # Check if we should start spoofing already saved targets
    with connect() as con:
        targets = con.execute("SELECT ip, mac FROM devices WHERE is_spoofed = 1").fetchall()
        if targets:
            spoofer.update_targets([{"ip": r["ip"], "mac": r["mac"]} for r in targets])
            spoofer.start()


@app.on_event("shutdown")
def _shutdown() -> None:
    spoofer.stop()


app.include_router(api_router)
app.include_router(ws.router)

