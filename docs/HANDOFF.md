# Implementation and verification handoff

## Domain and persistence

FastAPI owns authentication, pricing, order commands and kitchen release. Alembic revision `0001_service` creates the private schema's ledger, sessions, unique active visits, idempotency claims, counters, payments, immutable-to-runtime receipt records and event history. Revision `0002_projections` adds integer half-up tax calculation, adjusted line amounts, per-order bills and kitchen summaries. Guest quotes and accepted lines use the same database tax function.

The migration job uses the owner connection. Runtime privileges permit insertion of history and receipts, with updates restricted to operational tables. The development seed includes 24 items in seven categories, three fixed-price deals, burger options and tables 7 and 8. Rerunning the seed preserves manager edits.

Ran `.venv/Scripts/python.exe scripts/local.py test`. The integration suite created an empty PostgreSQL database, ran both migrations and used independent connections for competing parties, simultaneous rounds, racing settlement and duplicate tills. The worked shift finished at PKR 1,710 with PKR 290 change.

## Guest entry

The menu lives at `/`. A printed link opens `/?table=<opaque locator>`; the server returns the safe table label. Joining requires the current visit code. The guest cart supports options, notes, quantities, availability, pickup and advance dine-in. Tracking lives at `/track/<order UUID>`. The browser stores an uncertain submission's exact body and key for recovery.

API routes include `GET /api/menu`, `GET /api/table-links/{locator}`, `POST /api/visits/join`, `POST /api/quotes`, `POST /api/orders`, `POST /api/orders/{oid}/rounds` and scoped order reads. The API schema and generated TypeScript declarations are checked in. Ran `scripts/local.py openapi` using the project interpreter, followed by `npm.cmd run api:types`.

The mobile browser test dropped the original checkout response after the server committed, retried and received the existing pickup order. The dine-in preorder test verified that its first ticket appeared after seating with the arrival code.

## Staff operations

In `/staff`, the manager’s Menu tab uses the storefront’s photo cards and supports editing the price, description, image and availability. The Tables tab opens a printable sign on each active table card. `GET /api/admin/tables` supplies the guest-facing `menu_url` from `PUBLIC_BASE_URL`. Orders displays the table label beside the order number. These changes use the existing database schema.

The `/staff` workspace provides named sessions, order and date filters, table occupancy, visit-code rotation, seating, manual additions, preorder revisions, kitchen transitions and correction acknowledgements. Managers can edit the menu, table links, opening hours and billing policy. The frontend subscribes to `/api/staff/events`, reads authorized snapshots and polls after disconnection.

The browser suite used separate guest, front-of-house, kitchen and cashier sessions. A server added fries while the guest's first ticket was preparing. Both disconnected screens showed stale state, then recovered the committed bill and separate kitchen ticket after reconnection.

## Billing

`POST /api/orders/{oid}/adjustments` records reasoned voids, discounts, comps, offsets and charges. `POST /api/orders/{oid}/settle` checks the reviewed version, tender, fulfillment and acknowledgements. A successful transaction records the payment, receipt, order closure and table release together. `/receipt/<order UUID>` renders the stored snapshot for print or browser PDF output.

The integration suite checked the documented 1,075-minor-unit tax fixture, 25 minor units of change, insufficient cash, a zero-balance comp, stale settlement, single-payment uniqueness and reprint stability after a price edit. It also injected a failure before ticket release and verified rollback before retry.

## Acceptance coverage

| Scenarios | Verification |
|---|---|
| A01–A04 | Pickup fulfillment and settlement, waiting preorder, competing seating transactions, public QR and scoped visit exchange |
| A05–A07 | Worked shift, queue order, independent concurrent additions, original-key replay and intentional identical additions |
| A08–A11 | Quote changes, sold-out preorder revision, role-sensitive voids, durable kitchen notices, separate charges and discounts |
| A12–A15 | Tax and receipt history, stale bill and double-till races, release, new party and prior credential rejection |
| A16 | Guest and kitchen browser contexts taken offline during a staff addition and reconnected |
| A17–A20 | Unauthorized reads and writes, simulated rollback, pending cancellation, acknowledgement, empty visit release and fully comped settlement |
| A21 | Local-date history search, service mode and order-number filters |

## Release checks

- `npm.cmd run build` produced the optimized Next.js app and type-checked the frontend.
- `.venv/Scripts/python.exe scripts/local.py test` passed 12 PostgreSQL integration tests, including manager-only deal creation and replay of the same request.
- The five journeys in `.venv/Scripts/python.exe scripts/e2e.py` cover menu edits, publishing and ordering a deal, pickup and receipt reprints, shared QR service, and advance dine-in. The deal journey follows a manager-created bundle through checkout and checks the kitchen ticket for its included items.
- `.venv/Scripts/python.exe scripts/local.py openapi` and `npm.cmd run api:types` refreshed the contract for `POST /api/admin/deals` and `PATCH /api/admin/deals/{id}`. Deals use the existing menu-item, option, quote and order-line schema.
- With `PG_CLIENT_DIR` set, the browser runner used PostgreSQL 19 `pg_dump` and `pg_restore` to restore the shift to a separate database. It compared all 23 application tables, all application sequences and three receipt snapshots.
- The QR journey rendered both signs with print styles, decoded the images and used Table 7’s link to place an order. Staff saw one dashboard row labeled Table 7 before and after a second round. The two rounds appeared separately in the kitchen.
- The native Windows services were exercised locally. Docker Compose is supplied for development. Docker was unavailable on this host.

Production handoff requires the restaurant's public origin and Supabase staging connection, owner-approved menu, tax and operating hours, staff sign-off, a scan from the guest network, and a receipt test on the physical printer. The browser and database checks used the seeded development restaurant.
