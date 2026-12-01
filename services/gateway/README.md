# CidukDewa Gateway (Rust + Axum)

Edge gateway in front of the FastAPI backend.

- Reverse-proxies all routes to `UPSTREAM_URL` (default `http://localhost:8000`).
- Per-IP token-bucket rate limiting (`GATEWAY_RATE_MAX` per minute).
- `GET /health` — gateway status.
- `GET /gateway/upstream-health` — checks the upstream `/api/v1/health`.

## Run

```bash
UPSTREAM_URL=http://localhost:8000 GATEWAY_PORT=8080 cargo run
```

## Build

```bash
cargo build --release
```

The gateway carries no business logic; the FastAPI service remains the source of
truth for data and policy.
