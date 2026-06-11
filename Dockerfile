# ──────────────────────────────────────────────────────────────────────────────
# Fase 8 – Dockerfile optimizado para el Sys Toolkit API (FastAPI)
# Integra los módulos reales de la Fase 7: log_parser, inventory_manager,
# os_utils, threat_intel, network_models.
# ──────────────────────────────────────────────────────────────────────────────

FROM python:3.11-alpine

LABEL maintainer="fase8-devops"
LABEL description="Sys Toolkit API – Fase 7 dockerizada en Fase 8"

# Evitar archivos .pyc y activar logs sin buffer
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# ── Dependencias del sistema ───────────────────────────────────────────────────
# pandas y numpy necesitan compilación en Alpine → instalamos las herramientas
# de build. Las quitamos al final con --virtual para reducir el tamaño final.
RUN apk add --no-cache \
        gcc \
        g++ \
        musl-dev \
        libffi-dev \
        linux-headers \
        iputils   # para que check_ping funcione dentro del contenedor

# ── Dependencias Python (capa separada para aprovechar caché de Docker) ────────
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Código del toolkit (módulos de la Fase 7 + main.py de la Fase 8) ──────────
COPY app/ .

# Crear directorio de datos persistentes (montado como volumen en Compose)
RUN mkdir -p /app/data

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
