## Gadnet ERP (FastAPI) — Safe network monitor

This is a **safe** network monitoring “ERP”:
- Device inventory (CRUD)
- Safe discovery (ping sweep + ARP table) **without spoofing**
- CSV import/export
- Minimal web UI for operators

### Run locally (Windows / PowerShell)

```powershell
cd gadnet_erp
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open:
- API docs: `http://127.0.0.1:8000/docs`
- UI: `http://127.0.0.1:8000/ui/devices`

### Safe discovery
Trigger a scan:
- `POST /api/discovery/scan?local_ip=192.168.1.10`

This performs a safe ping sweep on the local `/24` and then reads the local ARP table.

