# Docker: Fundamentos Teóricos

## 1\. Máquinas Virtuales vs Contenedores

### Máquinas Virtuales (VM)

Una VM emula hardware completo. Encima del hardware físico se instala un **hipervisor** (VMware ESXi, KVM, VirtualBox) que gestiona múltiples sistemas operativos invitados. Cada VM tiene su propio kernel, drivers, sistema de archivos y binarios del SO. El resultado es un aislamiento total pero con un overhead elevado: una VM de Ubuntu puede ocupar 1–20 GB y tardar minutos en arrancar.

### Contenedores Docker

Un contenedor **no virtualiza hardware**. Comparte el kernel del host y usa características del propio Linux para aislar procesos:

|Característica del kernel|Función en Docker|
|-|-|
|**namespaces**|Aislan PID, red, sistema de archivos, usuarios y hostname de cada contenedor|
|**cgroups**|Limitan y miden el uso de CPU, memoria, I/O y red|
|**OverlayFS**|Sistema de archivos por capas que permite compartir capas base entre contenedores|

### ¿Qué comparte el contenedor con el host?

* El **kernel de Linux** (mismo kernel, misma versión).
* Los **recursos de hardware** (CPU, RAM, red física, disco).
* El **sistema de archivos del host** si se montan bind mounts.

### ¿Qué aísla el contenedor?

* **Sistema de archivos**: cada contenedor tiene su propia vista del FS gracias a OverlayFS.
* **Espacio de procesos**: un proceso del contenedor no puede ver procesos del host.
* **Red**: cada contenedor tiene su propia interfaz y tabla de rutas.
* **Usuarios**: el UID 0 dentro del contenedor puede no ser root en el host (con user namespaces).
* **Variables de entorno**: completamente independientes.

```
Host físico
├── Kernel Linux
│   ├── namespaces  (aislamiento)
│   └── cgroups     (límites de recursos)
├── Docker Engine (daemon)
│   ├── Contenedor A (nginx)   → vista aislada del kernel
│   ├── Contenedor B (python)  → vista aislada del kernel
│   └── Contenedor C (redis)   → vista aislada del kernel
└── Procesos del host
```

\---

## 2\. Conceptos Clave

### Imagen

Plantilla **inmutable** en capas que contiene el sistema de archivos, binarios, librerías y metadatos necesarios para ejecutar una aplicación. Es como una clase en POO: de ella se instancian los contenedores.

### Contenedor

**Instancia en ejecución** de una imagen. Es efímero por naturaleza: todo cambio en su sistema de archivos se pierde cuando se elimina, salvo que se usen volúmenes.

### Dockerfile

Archivo de texto con instrucciones declarativas para construir una imagen, capa a capa. Cada instrucción `RUN`, `COPY`, `ADD` genera una nueva capa.

### Docker Hub

**Registro público** de imágenes (hub.docker.com). Equivalente a GitHub pero para imágenes Docker. También existen registros privados (GitHub Container Registry, AWS ECR, Harbor).

### Capa (Layer)

Cada instrucción del Dockerfile que modifica el sistema de archivos genera una capa. Las capas son **inmutables y compartibles**: si dos imágenes usan la misma capa base `python:3.11-alpine`, esa capa se almacena una sola vez en disco.

### Registro

Servicio que almacena y distribuye imágenes Docker. Docker Hub es el registro por defecto. Una imagen se referencia como `registro/usuario/nombre:tag`.

\---

## 3\. Ciclo de Vida de un Contenedor

```
docker create → \\\\\\\\\\\\\\\[CREADO]
     ↓
docker start  → \\\\\\\\\\\\\\\[EN EJECUCIÓN]
     ↓          ↑
docker pause  → \\\\\\\\\\\\\\\[PAUSADO] → docker unpause → \\\\\\\\\\\\\\\[EN EJECUCIÓN]
     ↓
docker stop   → \\\\\\\\\\\\\\\[DETENIDO]
     ↓
docker rm     → \\\\\\\\\\\\\\\[ELIMINADO]
```

|Estado|Descripción|
|-|-|
|**Creado**|Sistema de archivos listo, proceso aún no iniciado|
|**En ejecución**|El proceso principal (`CMD`/`ENTRYPOINT`) está activo|
|**Pausado**|Proceso suspendido con `SIGSTOP`; la memoria se conserva|
|**Detenido**|Proceso terminado; el sistema de archivos del contenedor persiste|
|**Eliminado**|Todo el sistema de archivos efímero se borra definitivamente|

### ¿Qué ocurre con los datos al eliminar un contenedor?

Todo el sistema de archivos **interno** del contenedor se pierde. Solo sobreviven los datos almacenados en:

* **Volúmenes Docker** (`docker volume`): gestionados por Docker, persistentes.
* **Bind mounts**: directorio del host montado dentro del contenedor.

\---

## 4\. Diagrama: Host, Docker Engine y Contenedores

```
┌─────────────────────────────────────────────────────────────────┐
│                        HARDWARE FÍSICO                          │
│                  (CPU, RAM, Disco, Red)                         │
└─────────────────────────────┬───────────────────────────────────┘
                              │
┌─────────────────────────────▼───────────────────────────────────┐
│                    SISTEMA OPERATIVO HOST                       │
│              (Ubuntu 22.04 / macOS / Windows WSL2)              │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                    KERNEL LINUX                          │  │
│  │   namespaces │ cgroups │ OverlayFS │ iptables/netfilter  │  │
│  └──────────────────────────┬───────────────────────────────┘  │
│                             │                                   │
│  ┌──────────────────────────▼───────────────────────────────┐  │
│  │                   DOCKER ENGINE                          │  │
│  │      (dockerd daemon + containerd + runc)                │  │
│  └──────┬────────────────────────────────────────┬──────────┘  │
│         │                                        │             │
│  ┌──────▼──────┐  ┌──────────────┐  ┌───────────▼──────────┐  │
│  │ Contenedor  │  │ Contenedor   │  │ Contenedor           │  │
│  │  backend    │  │   redis      │  │    proxy (nginx)     │  │
│  │ :8000       │  │   :6379      │  │   :80 / :443         │  │
│  └─────────────┘  └──────────────┘  └──────────────────────┘  │
│         │                                        │             │
│         └──── Red virtual Docker (bridge) ───────┘             │
└─────────────────────────────────────────────────────────────────┘
```

\---

## 5\. Instrucciones Dockerfile Importantes

|Instrucción|Descripción|
|-|-|
|`FROM`|Imagen base. Toda imagen empieza aquí.|
|`WORKDIR`|Establece el directorio de trabajo para las instrucciones siguientes.|
|`COPY`|Copia archivos del contexto de build al sistema de archivos de la imagen.|
|`ADD`|Como `COPY` pero además descomprime tarballs y descarga URLs (usar con cautela).|
|`RUN`|Ejecuta un comando durante el build; genera una nueva capa.|
|`ENV`|Define variables de entorno disponibles en build time y runtime.|
|`ARG`|Variable solo disponible durante el build (no en el contenedor final).|
|`EXPOSE`|Documentativo: indica qué puerto usa la app (no lo abre automáticamente).|
|`CMD`|Comando por defecto al iniciar el contenedor. Sobreescribible con `docker run`.|
|`ENTRYPOINT`|Comando que siempre se ejecuta. `CMD` actúa como argumentos de ENTRYPOINT.|

### CMD vs ENTRYPOINT

```dockerfile
# Solo CMD: el comando completo es sobreescribible
CMD \\\\\\\\\\\\\\\["uvicorn", "main:app"]

# Solo ENTRYPOINT: el binario es fijo, solo cambian los argumentos
ENTRYPOINT \\\\\\\\\\\\\\\["uvicorn"]
CMD \\\\\\\\\\\\\\\["main:app", "--port", "8000"]

# Combinación recomendada:
ENTRYPOINT \\\\\\\\\\\\\\\["uvicorn"]          # El ejecutable es siempre uvicorn
CMD \\\\\\\\\\\\\\\["main:app", "--port", "8000"]  # Argumentos por defecto, sobreescribibles
```

### Por qué Alpine

`python:3.11-alpine` pesa \~50 MB frente a los \~900 MB de `python:3.11` basado en Debian. Alpine usa `musl libc` y `busybox` en lugar de `glibc` y `coreutils`. La contrapartida: algunos paquetes binarios de Python deben compilarse desde fuente (por eso se instalan `gcc` y `musl-dev`).

\---

## 6\. Redes en Docker

### Tipos nativos

|Tipo|Descripción|Uso|
|-|-|-|
|**bridge**|Red privada virtual. Contenedores se comunican entre sí y con el host vía NAT.|Desarrollo y producción local.|
|**host**|El contenedor comparte la red del host directamente. Sin aislamiento de red.|Alto rendimiento, sin NAT. Inseguro en producción.|
|**none**|Sin red. El contenedor está completamente aislado.|Procesamiento batch sin necesidad de red.|

### Service Discovery en Docker Compose

Docker Compose crea una red bridge personalizada y registra cada servicio con su **nombre de servicio** como hostname DNS interno. El servicio `backend` puede conectarse a `redis` simplemente usando `redis` como hostname; Docker Engine resuelve el nombre al IP interno del contenedor.

### Puerto publicado vs puerto expuesto internamente

* **Puerto publicado** (`ports: "80:80"`): el puerto del contenedor se mapea al host y es accesible desde fuera.
* **Puerto expuesto internamente** (`expose: "8000"`): visible solo entre contenedores de la misma red. No accesible desde el host ni desde internet.

\---

## 7\. Proxy Inverso y NGINX

### ¿Qué es un proxy inverso?

Un proxy **directo** actúa en nombre del cliente (oculta el cliente al servidor). Un proxy **inverso** actúa en nombre del servidor (oculta los servidores al cliente).

```
Cliente → \\\\\\\\\\\\\\\[proxy directo] → Internet → Servidor
Cliente → Internet → \\\\\\\\\\\\\\\[proxy inverso] → Servidores backend
```

### Por qué NGINX delante de una aplicación

1. **Gestión SSL/TLS**: NGINX termina HTTPS, el backend habla HTTP plano internamente.
2. **Rate limiting**: protege la API de abuso y ataques de fuerza bruta.
3. **Archivos estáticos**: NGINX sirve CSS, JS e imágenes sin tocar el backend (más eficiente).
4. **Load balancing**: distribuye tráfico entre múltiples instancias del backend.
5. **Caché**: puede cachear respuestas del backend.
6. **Seguridad**: oculta la tecnología y versión del backend.

### upstream y server block

* **upstream**: define un grupo de servidores backend al que NGINX puede reenviar peticiones.
* **server block**: configura un host virtual (puerto, nombre de dominio, SSL, rutas).

### NGINX vs Apache bajo carga

NGINX usa una arquitectura **event-driven asíncrona** (un proceso maneja miles de conexiones). Apache usa un modelo de **proceso/hilo por conexión**, que consume más memoria bajo alta concurrencia. Para cargas de trabajo I/O-bound (muchas conexiones simultáneas), NGINX es significativamente más eficiente.

\---

\## 8. Análisis de la imagen



\### Tamaño

| Imagen | ID | Tamaño en disco |

|--------|-----|----------------|

| sys-toolkit-docker-backend | 1a138b59c610 | 781 MB |

| nginx:1.25-alpine | 516475cc129d | 75.4 MB |

| redis:7-alpine | 6ab0b6e73817 | 57.8 MB |



\### Capas (docker history)

Las capas más pesadas son:

\- \*\*284 MB\*\* → `apk add gcc g++ musl-dev` (compiladores para pandas/numpy)

\- \*\*246 MB\*\* → `pip install -r requirements.txt` (dependencias Python)

\- \*\*520 KB\*\* → `COPY app/` (el código propio, muy ligero)



\### Técnicas de optimización

\- Usar imágenes pre-compiladas de pandas (`pandas` wheels) evitaría

&#x20; los 284 MB de compiladores.

\- Un build multietapa eliminaría gcc/g++ de la imagen final.

\---

\## 9. Experimento de persistencia de volúmenes



1\. Se guardó una entrada en el contenedor:

&#x20;  POST /entries → "\[2026-06-11T14:10:38] entrada de prueba de persistencia"



2\. Se eliminaron todos los contenedores:

&#x20;  docker compose down



3\. Se recrearon los contenedores:

&#x20;  docker compose up -d



4\. Se verificó que la entrada seguía ahí:

&#x20;  GET /entries → {"count":1,"entries":\["\[2026-06-11T14:10:38] entrada de prueba de persistencia"]}



\*\*Conclusión:\*\* Los datos persisten gracias al volumen nombrado `app\\\\\\\_data`.

Sin volumen, al hacer `docker compose down` los datos se perderían.

\---

\## 10. Uso de recursos (docker stats)



| Contenedor | CPU % | Memoria usada |

|------------|-------|---------------|

| fase8-proxy | 0.00% | 10.65 MiB |

| fase8-backend | 2.38% | 80.89 MiB |

| fase8-redis | 0.41% | 4.695 MiB |



\*\*Observaciones:\*\*

\- NGINX consume muy poca memoria (10 MB) al ser solo un proxy.

\- El backend consume más (80 MB) por cargar pandas y los módulos del toolkit.

\- Redis es extremadamente eficiente (4.7 MB) para el volumen de datos actual.

\---

\## 11. Uso de espacio en disco (docker system df)



| Tipo | Total | Activo | Tamaño |

|------|-------|--------|--------|

| Images | 3 | 3 | 1.446 GB |

| Containers | 3 | 3 | 110.6 KB |

| Local Volumes | 2 | 2 | 448.4 KB |

| Build Cache | 13 | 0 | 782.2 MB |





\*\*Observación:\*\* El 54% del espacio (540 KB) de la caché de build

es recuperable con `docker builder prune`.

