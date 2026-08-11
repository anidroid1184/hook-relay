# Hook Relay

> Relay de webhooks orientado a eventos con verificación HMAC, idempotencia y outbox transaccional.

[![CI](https://github.com/anidroid1184/hook-relay/actions/workflows/pages.yml/badge.svg)](https://github.com/anidroid1184/hook-relay/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## Descripción

**Hook Relay** es un servicio backend en Python que recibe webhooks de forma segura, garantiza procesamiento idempotente y entrega eventos a consumidores downstream mediante el patrón **transactional outbox**.

Diseñado como pieza de portafolio de nivel intermedio, demuestra prácticas de producción: firmas criptográficas, protección contra replay, persistencia atómica y reintentos con recuperación ante fallos.

## Características

- **Verificación HMAC-SHA256** con cabecera `X-Webhook-Signature` (`t=<timestamp>,v1=<hash>`)
- **Ventana de tolerancia temporal** configurable para rechazar replays
- **Idempotencia** por `X-Event-Id`: un evento se procesa una sola vez
- **Outbox transaccional**: evento + fila outbox en la misma transacción SQLite
- **Dispatcher en background** con reintentos exponenciales y recuperación post-crash
- **Endpoints admin** para listar y consultar estadísticas del outbox
- **Tests adversariales**: HMAC falsificado, replay, skew, duplicados concurrentes

## Inicio rápido

### Requisitos

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) o pip compatible con `pyproject.toml`

### Instalación

```bash
git clone https://github.com/anidroid1184/hook-relay.git
cd hook-relay
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
pre-commit install
```

### Ejecución

```bash
hook-relay
# o
uvicorn hook_relay.main:app --reload
```

La API queda disponible en `http://localhost:8000`. Documentación interactiva en `/docs`.

### Enviar un webhook firmado

```python
import hashlib
import hmac
import json
import time

import httpx

secret = "whsec_change_me_in_production"
payload = {"order_id": "ord_123", "amount": 99.99}
body = json.dumps(payload).encode()
timestamp = int(time.time())
signature = hmac.new(
    secret.encode(),
    f"{timestamp}.".encode() + body,
    hashlib.sha256,
).hexdigest()

response = httpx.post(
    "http://localhost:8000/webhooks/ingest",
    content=body,
    headers={
        "Content-Type": "application/json",
        "X-Webhook-Signature": f"t={timestamp},v1={signature}",
        "X-Event-Id": "evt_ord_123",
        "X-Event-Type": "order.created",
    },
)
print(response.json())
```

## Endpoints

| Método | Ruta | Descripción |
|--------|------|-------------|
| `POST` | `/webhooks/ingest` | Recibe webhook firmado |
| `GET` | `/health` | Health check |
| `GET` | `/admin/outbox` | Lista mensajes outbox |
| `GET` | `/admin/outbox/stats` | Estadísticas agregadas |

## Variables de entorno

Ver [`.env.example`](.env.example). Las más relevantes:

| Variable | Default | Descripción |
|----------|---------|-------------|
| `WEBHOOK_SECRET` | — | Secreto compartido para HMAC |
| `TIMESTAMP_TOLERANCE_SECONDS` | `300` | Ventana anti-replay |
| `DOWNSTREAM_URL` | — | URL del consumidor downstream |
| `MAX_RETRY_ATTEMPTS` | `5` | Reintentos máximos de entrega |

## Tests

```bash
pytest -v --cov=hook_relay --cov-report=term-missing
```

Incluye escenarios adversariales: firmas falsificadas, ataques de replay, skew de reloj, duplicados concurrentes y recuperación tras crash en dispatch.

## Documentación

- [Arquitectura](docs/architecture.md)
- [Referencia API](docs/api.md)
- [Despliegue](docs/deployment.md)

## Sitio

Landing page: [https://anidroid1184.github.io/hook-relay/](https://anidroid1184.github.io/hook-relay/)

## Licencia

MIT — ver [LICENSE](LICENSE).
