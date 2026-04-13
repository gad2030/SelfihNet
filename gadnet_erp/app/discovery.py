from __future__ import annotations

import csv
import ipaddress
import re
import socket
import subprocess
import threading
from datetime import datetime
from io import StringIO

try:
    from scapy.all import ARP, Ether, srp
    SCAPY_AVAILABLE = True
except ImportError:
    SCAPY_AVAILABLE = False

from .db import connect


_ARP_RE = re.compile(
    r"^\s*(?P<ip>(?:\d{1,3}\.){3}\d{1,3})\s+"
    r"(?P<mac>(?:[0-9a-fA-F]{2}[-:]){5}[0-9a-fA-F]{2}|(?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2})\s+"
    r"(?P<type>\w+)\s*$"
)


def _is_valid_host_ip(ip: str) -> bool:
    """Filter out broadcast, multicast, and loopback addresses."""
    try:
        addr = ipaddress.ip_address(ip)
        return not (
            addr.is_multicast or 
            addr.is_loopback or 
            addr.is_link_local or
            str(addr).endswith(".255") or 
            str(addr) == "255.255.255.255"
        )
    except Exception:
        return False


def guess_local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "192.168.1.10"
    finally:
        try:
            s.close()
        except Exception:
            pass


def _ping(ip: str, timeout_ms: int = 250) -> bool:
    try:
        cp = subprocess.run(
            ["ping", "-n", "1", "-w", str(timeout_ms), ip],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return cp.returncode == 0
    except Exception:
        return False


def _scapy_arp_scan(local_ip: str) -> dict[str, str]:
    if not SCAPY_AVAILABLE:
        return {}
    
    try:
        # Scan the /24 subnet
        ip_range = f"{local_ip}/24"
        ans, _ = srp(Ether(dst="ff:ff:ff:ff:ff:ff")/ARP(pdst=ip_range), timeout=2, verbose=False)
        
        result: dict[str, str] = {}
        for _, rcv in ans:
            ip = rcv.psrc
            if _is_valid_host_ip(ip):
                result[ip] = rcv.hwsrc.lower()
        return result
    except Exception:
        return {}


def _read_arp_table() -> dict[str, str]:
    try:
        cp = subprocess.run(
            ["arp", "-a"],
            capture_output=True,
            text=True,
            errors="ignore",
            check=False,
        )
    except Exception:
        return {}

    result: dict[str, str] = {}
    for line in cp.stdout.splitlines():
        m = _ARP_RE.match(line)
        if not m:
            continue
        ip = m.group("ip")
        if _is_valid_host_ip(ip):
            result[ip] = m.group("mac").replace("-", ":").lower()
    return result


def _iter_local_24(local_ip: str) -> list[str]:
    net = ipaddress.ip_network(f"{local_ip}/24", strict=False)
    return [str(host) for host in net.hosts()]


def _upsert(ip: str, *, mac: str = "", status: str = "unknown", name: str = "") -> None:
    if not _is_valid_host_ip(ip):
        return
    now = datetime.utcnow().isoformat()
    with connect() as con:
        cur = con.execute("SELECT id, ip, mac, name, status FROM devices WHERE ip = ?", (ip,))
        row = cur.fetchone()
        if row:
            new_mac = mac or row["mac"]
            new_name = name or row["name"]
            new_status = status or row["status"]
            con.execute(
                "UPDATE devices SET mac = ?, name = ?, status = ?, last_seen = ?, updated_at = ? WHERE ip = ?",
                (new_mac, new_name, new_status, now, now, ip),
            )
        else:
            con.execute(
                "INSERT INTO devices (ip, mac, name, status, last_seen, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ip, mac, name, status, now, now, now),
            )
        con.commit()


def run_scan(local_ip: str | None = None, *, workers: int = 64) -> dict[str, int | str]:
    local_ip = (local_ip or guess_local_ip()).strip()
    ips = _iter_local_24(local_ip)

    lock = threading.Lock()
    next_idx = 0
    total = len(ips)
    up_count = 0

    def worker():
        nonlocal next_idx, up_count
        while True:
            with lock:
                if next_idx >= total:
                    return
                ip = ips[next_idx]
                next_idx += 1
            if _ping(ip):
                _upsert(ip, status="up")
                with lock:
                    up_count += 1

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(max(1, workers))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # 2. ARP Table Scan (Reads OS cache populated by ping sweep)
    arp = _read_arp_table()
    for ip, mac in arp.items():
        _upsert(ip, mac=mac, status="seen")

    # 3. Scapy ARP Scan (Powerful direct discovery)
    scapy_arp = _scapy_arp_scan(local_ip)
    for ip, mac in scapy_arp.items():
        _upsert(ip, mac=mac, status="up")

    return {"local_ip": local_ip, "probed": total, "up": up_count + len(scapy_arp), "arp_seen": len(arp)}


def export_devices_csv() -> str:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["id", "ip", "mac", "name", "status", "last_seen", "created_at", "updated_at"])
    with connect() as con:
        cur = con.execute("SELECT * FROM devices ORDER BY ip")
        for d in cur.fetchall():
            writer.writerow(
                [
                    d["id"],
                    d["ip"],
                    d["mac"],
                    d["name"],
                    d["status"],
                    d["last_seen"] or "",
                    d["created_at"] or "",
                    d["updated_at"] or "",
                ]
            )
    return output.getvalue()

