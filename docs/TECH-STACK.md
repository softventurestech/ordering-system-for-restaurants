# Technology stack and delivery

| Layer | Choice | How the restaurant uses it |
|---|---|---|
| Guest and staff web UI | Next.js App Router, TypeScript, React, Tailwind CSS | A responsive guest menu, pickup tracking, table ordering, cashier dashboard and kitchen display in one web app. Use accessible forms, keyboard controls and a print stylesheet for receipts. |
| API | Python, FastAPI, Pydantic | One backend owns menu validation, table access, order commands, kitchen status and billing. Generate a typed frontend client from OpenAPI. |
| Database | PostgreSQL with SQLAlchemy 2, psycopg and Alembic | Persistent orders, locked transactions for simultaneous staff and guest edits, database constraints, receipt snapshots and migrations. |
| Live dashboard | Server-sent events (SSE) from FastAPI, HTTP commands, durable event table | Clients reload changed records. Short polling of the snapshot endpoint is the fallback. |
| Staff and guest sessions | Server-issued opaque session tokens in secure, HttpOnly cookies | Named staff accounts with scoped roles. Guests receive limited access to their pickup order or current table visit. Store token digests and expiry server-side. |
| Testing | pytest with a real PostgreSQL instance, Playwright for browser journeys | Exercise locks, competing writes, mobile ordering, two staff screens and printed receipts. |
| Runtime | Docker Compose for local web, API and database. Next.js service, long-running FastAPI service and managed PostgreSQL for production | Route /api and event streams through the same public origin. Allow long-lived SSE connections. |

### Repository layout

| Directory | Contents |
|---|---|
| apps/web | Guest and staff pages, typed client, reusable cart and order views |
| apps/api | HTTP routes, authentication, order/billing domain functions and event delivery |
| apps/api/migrations | Alembic migrations and data backfills |
| tests/e2e | Guest, waiter, kitchen and cashier journeys |
| docs | Data model, API contract, stack and release checks |

### Deployment contract

1. Supply database URL, public base URL, session/token secrets and environment name using the deployment secret store. Keep secrets on the server. Configure public origin and cookies consistently.
2. Run migrations once before sending traffic to the new release. Use a database role with only runtime permissions for the API. Seed roles and an initial manager using a one-time setup command. Demo menu data belongs to development.
3. Expose liveness and readiness endpoints. Readiness verifies database connectivity and required migrations. Log order, ticket, receipt and request identifiers. Omit contact numbers, visit codes, session tokens and raw QR/exchange secrets from logs.
4. Back up PostgreSQL automatically and rehearse a restore into a separate database. Monitor failed submissions, excessive queue waits, live-update lag and settlement conflicts.
5. Set restaurant name, currency, local time zone, hours and owner-approved tax/receipt settings before opening service. Print and test one QR for each table. Verify receipt layout against the restaurant's actual printer. External card collection and gateway integration are outside the first release. The cashier may record payment already taken by terminal.
