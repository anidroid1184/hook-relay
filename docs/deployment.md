# Despliegue

<!-- Generated: 2026-08-11 16:11:00 UTC -->

## Desarrollo local

1. Copiar `.env.example` a `.env` y configurar `WEBHOOK_SECRET`
2. Instalar dependencias: `pip install -e ".[dev]"`
3. Ejecutar: `hook-relay` o `uvicorn hook_relay.main:app --host 0.0.0.0 --port 8000`

## Producción

### Recomendaciones

- Usar PostgreSQL en lugar de SQLite para concurrencia real
- Rotar `WEBHOOK_SECRET` periódicamente
- Configurar `TIMESTAMP_TOLERANCE_SECONDS` según tolerancia de reloj entre emisor y relay
- Exponer solo `/webhooks/ingest` públicamente; restringir `/admin/*` por red o auth
- Ejecutar múltiples réplicas del dispatcher solo con base de datos que soporte locking (PostgreSQL `FOR UPDATE SKIP LOCKED`)

### Docker (ejemplo)

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml LICENSE README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY .env.example .env
EXPOSE 8000
CMD ["hook-relay"]
```

### GitHub Pages

El workflow `.github/workflows/pages.yml` publica el contenido de `site/` en cada push a `main`.

URL: [https://anidroid1184.github.io/hook-relay/](https://anidroid1184.github.io/hook-relay/)

## Monitoreo

- `/health` para liveness
- `/admin/outbox/stats` para alertas sobre acumulación de `pending` o `failed`
