# Fase 8 – Infraestructura Docker: Contenedores y Proxy Inverso

> **Toolkit DevOps dockerizado**: API FastAPI + Redis + NGINX como proxy inverso.  
> Toda la infraestructura arranca con **un solo comando**.

---

## Arquitectura

```
                    Internet
                       │
                    :80/:443
                       │
          ┌────────────▼────────────┐
          │      NGINX (proxy)      │  ← único punto de entrada
          │   rate limiting · TLS   │
          └────────────┬────────────┘
                       │  red: frontend
          ┌────────────▼────────────┐
          │    Backend (FastAPI)    │  ← nunca expuesto al host
          │      puerto 8000        │
          └──────────┬──────────────┘
                     │  red: internal (aislada)
          ┌──────────▼──────────────┐
          │    Redis (caché/DB)     │  ← nunca expuesto al host
          │      puerto 6379        │
          └─────────────────────────┘
```

| Servicio | Imagen base | Red | Puerto externo |
|----------|-------------|-----|----------------|
| `proxy`  | nginx:1.25-alpine | frontend | 80, 443 |
| `backend` | python:3.11-alpine | frontend + internal | — |
| `redis`  | redis:7-alpine | internal | — |

---

## Requisitos

- Docker Engine 24+ o Docker Desktop
- Docker Compose v2 (incluido en Docker Desktop y Docker Engine moderno)
- `openssl` (para generar certificados autofirmados)

---

## Despliegue rápido

```bash
# 1. Clonar el repositorio
git clone https://github.com/tu-usuario/fase8-docker.git
cd fase8-docker

# 2. Configurar variables de entorno
cp .env.example .env
# Edita .env y cambia REDIS_PASSWORD por una contraseña segura
# openssl rand -base64 32

# 3. Generar certificados TLS autofirmados
bash scripts/generate-certs.sh

# 4. Levantar toda la infraestructura
docker compose up -d

# 5. Verificar que todo está en marcha
docker compose ps
```

La API estará disponible en:
- **HTTP**: http://localhost (redirige a HTTPS)
- **HTTPS**: https://localhost (acepta el aviso del certificado autofirmado)
- **Swagger UI**: https://localhost/docs

---

## Endpoints de la API

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET`  | `/` | Bienvenida y entorno |
| `GET`  | `/health` | Healthcheck (API + Redis) |
| `GET`  | `/inventory` | Lista el inventario de infraestructura |
| `POST` | `/inventory/init` | Inicializa el inventario en Redis |
| `POST` | `/logs/parse` | Parsea una línea de log (con caché Redis) |
| `POST` | `/suspicious` | Reporta una IP sospechosa |
| `GET`  | `/suspicious` | Lista todas las IPs sospechosas |
| `DELETE` | `/suspicious/{ip}` | Elimina una IP sospechosa |
| `POST` | `/entries` | Guarda una entrada en archivo (demo volúmenes) |
| `GET`  | `/entries` | Lee las entradas persistidas |

---

## Comandos de gestión

```bash
# Ver estado de los contenedores
docker compose ps

# Ver logs en tiempo real
docker compose logs -f

# Ver logs de un servicio específico
docker compose logs -f backend

# Reconstruir el backend sin tocar Redis ni NGINX
docker compose up -d --build backend

# Escalar el backend a 3 instancias (requiere eliminar container_name)
docker compose up -d --scale backend=3

# Ver uso de recursos en tiempo real
docker stats

# Detener la infraestructura (conserva volúmenes)
docker compose down

# Detener y eliminar también los volúmenes (¡borra datos de Redis!)
docker compose down -v

# Limpiar recursos no utilizados del sistema
docker system prune -a --volumes
```

---

## Gestión de volúmenes

```bash
# Listar volúmenes
docker volume ls

# Inspeccionar el volumen de Redis
docker volume inspect fase8_redis_data

# Entrar al contenedor de Redis para inspeccionar datos
docker compose exec redis redis-cli -a "$REDIS_PASSWORD"
```

---

## Variables de entorno

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `APP_ENV` | Entorno de la app | `production` |
| `REDIS_PASSWORD` | Contraseña de Redis | `s3cr3t_p4ssw0rd` |

**Importante**: nunca incluyas secretos directamente en el `Dockerfile` ni en `docker-compose.yml`. Usa siempre el archivo `.env` (que está en `.gitignore`) y `.env.example` como plantilla pública.

---

## Estructura del repositorio

```
fase8/
├── Dockerfile              # Imagen del backend (python:3.11-alpine)
├── docker-compose.yml      # Orquestación de 3 servicios
├── .env.example            # Plantilla de variables de entorno
├── .dockerignore           # Excluye archivos del contexto de build
├── .gitignore
│
├── app/
│   ├── main.py             # API FastAPI
│   └── requirements.txt
│
├── nginx/
│   ├── nginx.conf          # Configuración principal de NGINX
│   ├── conf.d/
│   │   └── default.conf    # Virtual host: HTTP→HTTPS + proxy_pass
│   ├── certs/              # Certificados TLS (generados localmente, en .gitignore)
│   └── static/             # Archivos estáticos servidos por NGINX
│
├── scripts/
│   └── generate-certs.sh   # Genera certificados autofirmados
│
└── docs/
    └── docker-teoria.md    # Documentación teórica completa
```

---

## Seguridad implementada

- **NGINX como único punto de entrada**: el backend y Redis no tienen puertos expuestos al host.
- **Red interna aislada**: Redis solo es accesible desde el backend, no desde NGINX.
- **Autenticación Redis**: contraseña obligatoria vía variable de entorno.
- **TLS 1.2/1.3**: cifrado en tránsito. HTTP redirige automáticamente a HTTPS.
- **Rate limiting**: 10 req/s por IP, ráfagas de 20. Protege contra fuerza bruta.
- **Cabeceras de seguridad**: `X-Frame-Options`, `X-Content-Type-Options`, `HSTS`.
- **Secretos fuera del código**: `.env` en `.gitignore`, plantilla en `.env.example`.

---

## Troubleshooting

**El backend no arranca porque Redis no está listo:**
```bash
docker compose logs redis   # Ver si Redis está inicializándose
docker compose restart backend
```

**Error de certificado TLS en el navegador:**
Los certificados son autofirmados. En Chrome: "Configuración avanzada → Continuar de todos modos". En curl: usa `-k` o `--insecure`.

**Verificar que NGINX enruta correctamente:**
```bash
curl -k https://localhost/health
curl -k https://localhost/docs
```

---

## Integración con el Toolkit de la Fase 7

Esta API dockeriza **todos los módulos** del toolkit CLI desarrollado en la Fase 7:

| Módulo Fase 7 | Endpoints expuestos en la API |
|---------------|-------------------------------|
| `os_utils.py` | `POST /ping`, `GET /disk` |
| `log_parser.py` | `GET /logs/failed-ips`, `GET /logs/accepted-ips` |
| `threat_intel.py` | `GET /threat-intel/{ip}`, `POST /threat-intel/bulk` |
| `inventory_manager.py` | `GET /inventory`, `/inventory/windows`, `/inventory/low-ram`, `/inventory/vulnerable`, `/inventory/by-department` |
| `network_models.py` | `POST /audit-device` (Server / Router / Switch) |
| Redis SET | `POST /suspicious`, `GET /suspicious`, `DELETE /suspicious/{ip}` |

### Ejemplo de uso rápido

```bash
# Ping a un host
curl -k -X POST https://localhost/ping \
  -H "Content-Type: application/json" \
  -d '{"host": "8.8.8.8"}'

# IPs con más fallos SSH del auth.log (con caché Redis)
curl -k https://localhost/logs/failed-ips

# Geolocalizar una IP sospechosa
curl -k https://localhost/threat-intel/185.220.101.1

# Inventario de servidores vulnerables
curl -k https://localhost/inventory/vulnerable

# Auditoría de un servidor concreto
curl -k -X POST https://localhost/audit-device \
  -H "Content-Type: application/json" \
  -d '{"hostname":"web-01","ip":"10.0.0.5","mac":"aa:bb:cc:dd:ee:ff","device_type":"server","os_name":"Ubuntu 22.04","ram_gb":2,"open_ports":[22,80,443]}'
```
