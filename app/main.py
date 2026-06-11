"""
Fase 8 - API REST del Sys Toolkit
Dockeriza el toolkit de Python de la Fase 7 como API FastAPI.
Integra: log_parser, inventory_manager, os_utils, threat_intel, network_models.
"""

import os
import json
import hashlib
from datetime import datetime
from typing import Optional

import redis
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# ── Módulos del toolkit de la Fase 7 (copiados al contenedor) ─────────────────
from log_parser import parse_auth_log, count_failed_ips, get_accepted_ips
from inventory_manager import (
    load_inventory,
    filter_windows_servers,
    filter_low_ram,
    filter_vulnerable_servers,
    group_by_department,
)
from os_utils import check_ping, check_disk_space as _check_disk
from threat_intel import geolocate_ip, enrich_ips_table
from network_models import Server, Router, Switch

# ── Configuración ──────────────────────────────────────────────────────────────
REDIS_HOST     = os.getenv("REDIS_HOST", "redis")
REDIS_PORT     = int(os.getenv("REDIS_PORT", 6379))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
APP_ENV        = os.getenv("APP_ENV", "development")

INVENTORY_CSV  = os.getenv("INVENTORY_CSV", "data/inventory.csv")
AUTH_LOG       = os.getenv("AUTH_LOG", "data/auth.log")
ENTRIES_FILE   = "/app/data/entries.txt"

# ── Conexión Redis ─────────────────────────────────────────────────────────────
def get_redis() -> redis.Redis:
    return redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        password=REDIS_PASSWORD or None,
        decode_responses=True,
    )

# ── Modelos de request ─────────────────────────────────────────────────────────
class PingRequest(BaseModel):
    host: str

class LogParseRequest(BaseModel):
    log_path: Optional[str] = AUTH_LOG

class SuspiciousIP(BaseModel):
    ip: str
    reason: Optional[str] = "sin especificar"

class TextEntry(BaseModel):
    text: str

class NetworkDeviceRequest(BaseModel):
    hostname: str
    ip: str
    mac: str
    device_type: str        # "server" | "router" | "switch"
    department: Optional[str] = "General"
    os_name: Optional[str] = "Linux"
    ram_gb: Optional[int] = 8
    open_ports: Optional[list[int]] = []
    model: Optional[str] = "Desconocido"
    vlans: Optional[list[int]] = []
    port_count: Optional[int] = 24
    managed: Optional[bool] = True

# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Sys Toolkit API – Fase 8",
    description=(
        "API REST del toolkit de administración de sistemas (Fase 7) "
        "dockerizado con FastAPI, Redis y NGINX como proxy inverso."
    ),
    version="2.0.0",
)

# ══════════════════════════════════════════════════════════════════════════════
# ESTADO
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/", tags=["Estado"])
def root():
    return {"app": "Sys Toolkit API", "version": "2.0.0", "env": APP_ENV}


@app.get("/health", tags=["Estado"])
def health():
    """Healthcheck: verifica la API y la conexión con Redis."""
    try:
        r = get_redis()
        r.ping()
        redis_status = "ok"
    except Exception as e:
        redis_status = f"error: {e}"

    return {
        "status": "ok" if redis_status == "ok" else "degraded",
        "timestamp": datetime.utcnow().isoformat(),
        "redis": redis_status,
        "env": APP_ENV,
    }

# ══════════════════════════════════════════════════════════════════════════════
# OS UTILS – ping y disco
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/ping", tags=["OS Utils"])
def ping_host(req: PingRequest):
    """Envía un ping al host indicado (usa os_utils.check_ping)."""
    result = check_ping(req.host)
    return {
        "host": req.host,
        "reachable": result,
        "status": "✅ RESPONDE" if result else "❌ SIN RESPUESTA",
    }


@app.get("/disk", tags=["OS Utils"])
def disk_usage(path: str = "/"):
    """Devuelve el uso de disco de una partición (usa os_utils internamente)."""
    import shutil, os as _os
    if not _os.path.exists(path):
        raise HTTPException(status_code=404, detail=f"Ruta '{path}' no existe")
    u = shutil.disk_usage(path)
    total_gb = u.total / (1024 ** 3)
    used_gb  = u.used  / (1024 ** 3)
    free_gb  = u.free  / (1024 ** 3)
    free_pct = (u.free / u.total) * 100
    return {
        "path": path,
        "total_gb": round(total_gb, 2),
        "used_gb":  round(used_gb, 2),
        "free_gb":  round(free_gb, 2),
        "free_pct": round(free_pct, 1),
        "alert": free_pct < 20.0,
    }

# ══════════════════════════════════════════════════════════════════════════════
# LOG PARSER – auditoría SSH
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/logs/failed-ips", tags=["Log Parser"])
def failed_ips(log_path: str = AUTH_LOG, limit: int = 15):
    """
    Parsea el auth.log y devuelve las IPs con más intentos fallidos.
    Cachea el resultado en Redis durante 2 minutos (usa log_parser).
    """
    cache_key = f"log_failed:{hashlib.md5(log_path.encode()).hexdigest()}"
    try:
        r = get_redis()
        cached = r.get(cache_key)
        if cached:
            return {"source": "cache", **json.loads(cached)}
    except Exception:
        r = None

    try:
        failed = parse_auth_log(log_path)
        counts = count_failed_ips(failed, log_path)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    top = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:limit]
    result = {
        "total_unique_ips": len(counts),
        "top_ips": [{"ip": ip, "attempts": n} for ip, n in top],
    }
    if r:
        r.setex(cache_key, 120, json.dumps(result))

    return {"source": "parsed", **result}


@app.get("/logs/accepted-ips", tags=["Log Parser"])
def accepted_ips(log_path: str = AUTH_LOG):
    """Devuelve las IPs con logins exitosos del auth.log."""
    try:
        ips = get_accepted_ips(log_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"count": len(ips), "ips": sorted(ips)}

# ══════════════════════════════════════════════════════════════════════════════
# THREAT INTEL – geolocalización
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/threat-intel/{ip}", tags=["Threat Intel"])
def threat_intel_ip(ip: str):
    """
    Geolocaliza una IP con ipinfo.io (usa threat_intel.geolocate_ip).
    Cachea el resultado en Redis durante 1 hora.
    """
    cache_key = f"geoip:{ip}"
    try:
        r = get_redis()
        cached = r.get(cache_key)
        if cached:
            return {"source": "cache", "data": json.loads(cached)}
    except Exception:
        r = None

    data = geolocate_ip(ip)

    if r:
        r.setex(cache_key, 3600, json.dumps(data))

    return {"source": "api", "data": data}


@app.post("/threat-intel/bulk", tags=["Threat Intel"])
def threat_intel_bulk(log_path: str = AUTH_LOG, top_n: int = 5):
    """
    Geolocaliza las N IPs más agresivas del auth.log.
    Combina log_parser + threat_intel.
    """
    try:
        failed = parse_auth_log(log_path)
        counts = count_failed_ips(failed, log_path)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    top_ips = dict(sorted(counts.items(), key=lambda x: x[1], reverse=True)[:top_n])
    results = []
    for ip, attempts in top_ips.items():
        geo = geolocate_ip(ip)
        results.append({"ip": ip, "attempts": attempts, **geo})

    return {"count": len(results), "results": results}

# ══════════════════════════════════════════════════════════════════════════════
# INVENTORY – gestión de inventario CSV
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/inventory", tags=["Inventario"])
def get_inventory():
    """Carga y devuelve el inventario completo desde el CSV."""
    try:
        df = load_inventory(INVENTORY_CSV)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return {
        "total": len(df),
        "columns": list(df.columns),
        "servers": df.to_dict(orient="records"),
    }


@app.get("/inventory/windows", tags=["Inventario"])
def inventory_windows():
    """Filtra y devuelve solo los servidores Windows."""
    df = load_inventory(INVENTORY_CSV)
    win = filter_windows_servers(df)
    return {"count": len(win), "servers": win.to_dict(orient="records")}


@app.get("/inventory/low-ram", tags=["Inventario"])
def inventory_low_ram(threshold_gb: int = 4):
    """Filtra servidores con RAM menor al umbral indicado."""
    df = load_inventory(INVENTORY_CSV)
    low = filter_low_ram(df, threshold_gb)
    return {"threshold_gb": threshold_gb, "count": len(low), "servers": low.to_dict(orient="records")}


@app.get("/inventory/vulnerable", tags=["Inventario"])
def inventory_vulnerable():
    """Devuelve servidores vulnerables o desactualizados."""
    df = load_inventory(INVENTORY_CSV)
    vuln = filter_vulnerable_servers(df)
    return {"count": len(vuln), "servers": vuln.to_dict(orient="records")}


@app.get("/inventory/by-department", tags=["Inventario"])
def inventory_by_department():
    """Agrupa el inventario por departamento."""
    df = load_inventory(INVENTORY_CSV)
    dept = group_by_department(df)
    return {"departments": dept.to_dict(orient="records")}

# ══════════════════════════════════════════════════════════════════════════════
# NETWORK MODELS – auditoría de dispositivos OOP
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/audit-device", tags=["Network Models"])
def audit_device(req: NetworkDeviceRequest):
    """
    Instancia el modelo OOP correcto (Server/Router/Switch) y
    devuelve las directrices de auditoría del dispositivo.
    Usa network_models de la Fase 7.
    """
    dtype = req.device_type.lower()
    checklist = []

    if dtype == "server":
        dev = Server(
            hostname=req.hostname, ip=req.ip, mac=req.mac,
            department=req.department, os_name=req.os_name,
            ram_gb=req.ram_gb, open_ports=req.open_ports,
        )
        if req.ram_gb < 4:
            checklist.append(f"🚨 RAM MUY BAJA ({req.ram_gb} GB) — riesgo de OOM")
        checklist += [
            "🔐 Deshabilitar login root por SSH",
            "🔑 Autenticación por clave pública",
            f"🚪 Revisar puertos abiertos: {req.open_ports}",
            "🛡️ Configurar ufw/iptables y fail2ban",
        ]
        if req.os_name and "windows" in req.os_name.lower():
            checklist += ["⚠️ Revisar Windows Defender y RDP", "🔄 Verificar Windows Update"]

    elif dtype == "router":
        dev = Router(
            hostname=req.hostname, ip=req.ip, mac=req.mac,
            department=req.department, model=req.model,
            vlans=req.vlans,
        )
        checklist = [
            "🔒 Cambiar credenciales por defecto",
            "🛡️ Usar HTTPS o SSH únicamente",
            f"📋 Revisar ACLs para VLANs: {req.vlans}",
            "📡 Deshabilitar Telnet y SNMP v1/v2",
            "📝 Habilitar logging centralizado (syslog)",
        ]

    elif dtype == "switch":
        dev = Switch(
            hostname=req.hostname, ip=req.ip, mac=req.mac,
            department=req.department, port_count=req.port_count,
            managed=req.managed,
        )
        checklist = [
            "🔒 Acceso de gestión solo desde VLAN admin",
            "🚫 Deshabilitar puertos no usados",
            "🛡️ Activar Port Security y 802.1X",
            "📋 Documentar asignación de puertos a VLANs",
        ]
        if not req.managed:
            checklist.insert(0, "⚠️ Switch NO gestionado — considerar reemplazar")
    else:
        raise HTTPException(status_code=400, detail=f"device_type '{dtype}' no válido. Usa: server, router, switch")

    return {
        "device": req.device_type,
        "hostname": req.hostname,
        "ip": req.ip,
        "department": req.department,
        "audit_checklist": checklist,
    }

# ══════════════════════════════════════════════════════════════════════════════
# IPs SOSPECHOSAS – Redis SET (paso 13 del ejercicio)
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/suspicious", tags=["Seguridad"])
def report_ip(entry: SuspiciousIP):
    """Añade una IP al conjunto de IPs sospechosas en Redis."""
    r = get_redis()
    r.sadd("suspicious_ips", entry.ip)
    r.hset(f"ip_meta:{entry.ip}", mapping={
        "reason": entry.reason,
        "reported_at": datetime.utcnow().isoformat(),
    })
    return {"message": f"IP {entry.ip} reportada", "reason": entry.reason}


@app.get("/suspicious", tags=["Seguridad"])
def list_suspicious():
    """Lista todas las IPs sospechosas registradas en Redis."""
    r = get_redis()
    ips = list(r.smembers("suspicious_ips"))
    details = [{"ip": ip, **r.hgetall(f"ip_meta:{ip}")} for ip in ips]
    return {"count": len(details), "ips": details}


@app.delete("/suspicious/{ip}", tags=["Seguridad"])
def remove_ip(ip: str):
    """Elimina una IP del conjunto de sospechosas."""
    r = get_redis()
    removed = r.srem("suspicious_ips", ip)
    r.delete(f"ip_meta:{ip}")
    if not removed:
        raise HTTPException(status_code=404, detail="IP no encontrada")
    return {"message": f"IP {ip} eliminada"}

# ══════════════════════════════════════════════════════════════════════════════
# PERSISTENCIA – volúmenes Docker (paso 8 del ejercicio)
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/entries", tags=["Persistencia"])
def add_entry(entry: TextEntry):
    """Guarda una entrada en archivo dentro del contenedor (demo de volúmenes)."""
    os.makedirs(os.path.dirname(ENTRIES_FILE), exist_ok=True)
    line = f"[{datetime.utcnow().isoformat()}] {entry.text}\n"
    with open(ENTRIES_FILE, "a") as f:
        f.write(line)
    return {"message": "Entrada guardada", "content": line.strip()}


@app.get("/entries", tags=["Persistencia"])
def get_entries():
    """Lee todas las entradas del archivo persistente."""
    if not os.path.exists(ENTRIES_FILE):
        return {"entries": [], "note": "Aún no hay entradas guardadas"}
    with open(ENTRIES_FILE, "r") as f:
        lines = [l.strip() for l in f if l.strip()]
    return {"count": len(lines), "entries": lines}
