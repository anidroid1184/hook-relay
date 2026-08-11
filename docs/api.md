# Referencia API

<!-- Generated: 2026-08-11 16:11:00 UTC -->

## POST `/webhooks/ingest`

Recibe un webhook firmado y lo encola para entrega downstream.

### Cabeceras requeridas

| Cabecera | Descripción |
|----------|-------------|
| `X-Webhook-Signature` | Formato `t=<unix_ts>,v1=<hmac_sha256_hex>` |
| `X-Event-Id` | Identificador único del evento (idempotencia) |
| `X-Event-Type` | Tipo de evento (ej. `payment.completed`) |
| `Content-Type` | `application/json` |

### Cuerpo

JSON object arbitrario.

### Respuestas

**200 OK**

```json
{
  "event_id": "evt_123",
  "status": "accepted",
  "duplicate": false
}
```

**401 Unauthorized** — firma inválida, ausente o timestamp fuera de ventana.

**400 Bad Request** — cabeceras faltantes o JSON inválido.

---

## GET `/health`

Health check del servicio.

```json
{
  "status": "ok",
  "app": "hook-relay",
  "version": "0.1.0"
}
```

---

## GET `/admin/outbox`

Lista mensajes outbox con paginación.

### Query params

| Param | Tipo | Default | Descripción |
|-------|------|---------|-------------|
| `status` | string | — | Filtrar por `pending`, `processing`, `delivered`, `failed` |
| `limit` | int | 50 | Máximo 200 |
| `offset` | int | 0 | Desplazamiento |

### Respuesta

```json
{
  "items": [
    {
      "id": 1,
      "event_id": "evt_123",
      "status": "pending",
      "attempts": 0,
      "last_error": null,
      "created_at": "2026-08-11T16:00:00Z",
      "updated_at": "2026-08-11T16:00:00Z",
      "delivered_at": null
    }
  ],
  "total": 1,
  "limit": 50,
  "offset": 0
}
```

---

## GET `/admin/outbox/stats`

Estadísticas agregadas por estado.

```json
{
  "pending": 3,
  "processing": 0,
  "delivered": 12,
  "failed": 1,
  "total": 16
}
```
