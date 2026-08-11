# Arquitectura

<!-- Generated: 2026-08-11 16:11:00 UTC -->

## Visión general

Hook Relay implementa un pipeline de ingestión y entrega de webhooks con garantías de consistencia y seguridad.

```
┌─────────────┐     HMAC + headers      ┌──────────────┐
│  Proveedor  │ ──────────────────────► │  FastAPI     │
│  webhook    │                         │  /webhooks   │
└─────────────┘                         └──────┬───────┘
                                               │
                                    transacción atómica
                                               │
                         ┌─────────────────────┴─────────────────────┐
                         ▼                                           ▼
                  webhook_events                              outbox_messages
                         │                                           │
                         │                              OutboxDispatcher
                         │                                           │
                         └───────────────────┬───────────────────────┘
                                             ▼
                                    Consumidor downstream
```

## Componentes

### Capa de seguridad (`security/`)

- Verificación HMAC-SHA256 sobre `{timestamp}.{body}`
- Validación de formato de cabecera y comparación en tiempo constante
- Rechazo de timestamps fuera de la ventana configurada

### Servicios (`services/`)

- **webhook.py**: ingestión idempotente con inserción atómica evento + outbox
- **outbox.py**: consultas admin, claim de mensajes, entrega con reintentos, recuperación de mensajes stale

### Dispatcher (`dispatcher/`)

Worker asyncio que:

1. Recupera mensajes en estado `processing` obsoletos (crash recovery)
2. Reclama lotes de mensajes `pending`
3. Entrega vía HTTP POST al downstream configurado
4. Aplica backoff exponencial en fallos

### Persistencia

SQLite con SQLAlchemy 2.0 async. Tablas:

- `webhook_events`: registro inmutable del evento recibido
- `outbox_messages`: cola de entrega con estado, intentos y errores

## Patrón Transactional Outbox

El evento y la fila outbox se insertan en la **misma transacción**. Si la transacción falla, ninguno persiste. El dispatcher lee la outbox de forma independiente, desacoplando la latencia de entrega downstream de la respuesta HTTP al emisor.

## Idempotencia

La restricción `UNIQUE(event_id)` en ambas tablas garantiza que reenvíos del mismo evento no generen duplicados. La API responde `200` con `duplicate: true` en lugar de error.

## Recuperación ante fallos

Mensajes en estado `processing` más antiguos que el umbral configurable se resetean a `pending`, cubriendo el escenario de crash del dispatcher entre claim y commit de entrega.
