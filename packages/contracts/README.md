# Shared contracts

The frontend and services share typed contracts:

- **API**: OpenAPI is served by FastAPI at `/api/openapi.json` (and Swagger UI at
  `/api/docs`). JSON request/response schemas live in `services/api/app/schemas.py`.
- **Frontend**: TypeScript mirrors of the API types live in
  `apps/web/src/lib/types.ts`.
- **AI output**: the authoritative schema is the Pydantic `AIAnalysis` model in
  `services/api/app/schemas.py`; the crawler returns a stable observation JSON
  shape documented in `services/crawler/crawler/inspector.py`.

When an API schema changes, update `apps/web/src/lib/types.ts` to match.
