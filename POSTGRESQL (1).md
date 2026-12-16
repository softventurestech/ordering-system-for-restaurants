# Supabase PostgreSQL database

Use UUIDs for internal entity IDs, timestamptz for event times, positive integer quantities, and bigint amounts in the configured currency's smallest unit. Display timestamps in restaurant local time. Keep the order number, kitchen queue number and receipt number as separate human-readable fields. Never use a display number as a guest credential.

### Hosting and connections

Supabase hosts the restaurant’s production PostgreSQL database. When a guest adds food, FastAPI uses one SQL transaction to update the order, save the new kitchen ticket and record the dashboard event. Next.js reads the committed result through FastAPI.

| Component | Configuration |
|---|---|
| FastAPI | Set the server-only `DATABASE_URL` to the project’s PostgreSQL connection string for a limited runtime role. Use a direct connection when reachable, or Supavisor session mode for an IPv4-only host. Use TLS with certificate verification for hosted connections. |
| Alembic | Read `MIGRATION_DATABASE_URL` in the migration job. Use a separate schema-owner role. Apply versioned migrations to the application schema and keep Supabase-managed schemas outside Alembic’s scope. |
| Database access | Store restaurant tables in a private `restaurant` schema. Grant the API role the schema and object permissions its operations require. Disable the Supabase Data API for this project. Browsers access menu, guest and staff data through the existing FastAPI endpoints. |
| Development and testing | Run local PostgreSQL with the same application schema and migrations. Before production, run the concurrency and billing acceptance cases against a separate Supabase staging project using the runtime role. |

Connection modes and Data API configuration are documented in the [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres) and [Data API guide](https://supabase.com/docs/guides/api/securing-your-api).

### Tables and relationships

| Table | Important fields and constraints |
|---|---|
| restaurant_settings | One row with currency, minor-unit scale, time zone, hours and active pricing policy version. |
| staff_users, staff_sessions | Named user, password hash, roles, active flag. Session token digest unique, expiry, revocation, staff FK. |
| menu_categories, menu_items, menu_options | Category, names, prices or option deltas, applicable item, allowed option counts, tax rate in basis points, availability, archive flag and menu revision. Preserve referenced IDs on archive. |
| dining_tables | Unique table label, QR locator digest unique, active flag. A manager can rotate a compromised locator and reprint the QR. |
| table_visits | Table FK, opened_at, ended_at, join-code digest and expiry. Unique partial index on table_id where ended_at IS NULL. |
| orders | Unique order_no, mode (pickup or dine_in), visit FK nullable and unique, stage, billing_state, currency, pricing policy snapshot, version, timestamps. Store guest contact and arrival-code digest only where needed. Pickup has no visit. A dine-in preorder gains its visit at seating. |
| guest_sessions | Token digest, scope, order or visit FK, expiry and revocation. Verify target scope on every read and write. |
| order_rounds | Order FK, round_no, source, staff actor where applicable and accepted_at. UNIQUE(order_id, round_no). A waiting preorder has one accepted unreleased round. |
| order_lines | Round FK, item FK, positive quantity, item/option label snapshots, unit_net_minor including selected option deltas, tax rate snapshot and notes. |
| kitchen_tickets | Round FK unique, queue_no unique, state, release/start/ready/handoff timestamps and actor IDs. A ticket references its round's kitchen lines. |
| kitchen_notices | Ticket FK, order event/version, revised quantities, reason, created_at, acknowledged_at and staff actor. Index outstanding notices. |
| adjustments | Order FK, line FK if applicable, kind, quantity or amount, tax treatment, reason, actor and timestamp. Append-only. Validate that the line belongs to the order and net quantity stays nonnegative. |
| payments | Order FK, tender type, applied amount, cash received/change if applicable, staff actor, time and unique operation key. First release records a single successful full settlement per order. |
| receipts | Unique receipt_no and order_id, issued_at, immutable JSON snapshot of line quantities, prices, voids, taxes, totals and tender. |
| command_results | Unique (actor_scope, command_type, idempotency_key), canonical request hash, saved status and result. Keep successful command keys for the full writable life of the order plus the supported retry window. |
| service_counters | Key and last_value for the kitchen release sequence. Allocate under row lock within the release transaction. Index the waiting lane on (state, queue_no). |
| order_events | Event ID, order FK, order_version, event type, actor, affected ticket/adjustment IDs, timestamp and reason where relevant. Unique (order_id, order_version) for a single summary event per order command. Index order_id and version. |

Use foreign keys on all relationships. Enforce unique settlement and unique receipt in PostgreSQL. Index orders by stage and created_at, rounds by order and number, and visits by table. Use check constraints for allowed states, amounts and quantities. Cross-row rules such as “served lines cannot be voided by a waiter” belong in the transactional service. Restrict updates/deletes to historical rows through application privileges or database triggers. Keep guest data out of general event payloads.

### Command transaction

1. Authenticate and validate basic input. Claim the idempotency key using a unique insert inside the transaction. Concurrent copies wait for the first result. A repeated key with identical content returns its saved response. A different payload with that key returns a conflict.
2. Lock the table row first on seating, release or turnover, then the relevant visit, order and ticket rows in that order. For a normal addition lock the order. On every path recheck membership and writable state under the lock. Lock affected menu rows in stable ID order when checking the quote against concurrent availability/price edits.
3. For a submitted addition, allocate the next round number under the order lock. Insert the new round and lines, take the kitchen counter lock and insert one ticket. Seating releases the existing preorder round exactly once using its remaining nonvoided quantities. A guest-approved replacement is recorded as a new line on that unreleased round. Unreleased preorders have no ticket. An empty walk-in visit's open order is created at seating so two phones always append to the same order.
4. Recalculate totals from stored snapshots and adjustments. Increment the order version, insert the event and store the result. Commit before any client notification. A rollback removes the round, ticket, charge, event and key claim together.
5. Treat pure additions as independent commands. Serialize them without requiring an unchanged order version. For void, seat, close, cancel and settle use a reviewed version or equivalent conditional write. Return the latest summary on a conflict. Retry transient database serialization failures with the same command key.

### Price calculation

First release uses tax-exclusive prices and one currency per order. Store option prices in the accepted unit net price. Snapshot the active policy on order creation and the accepted item rates and prices per line. A menu price edit affects future rounds after the guest reviews the new quote.

- Remaining line basis = accepted unit price × (ordered quantity − voided quantity).
- A manager can apply a fixed line discount up to the remaining line basis. A comp is a full remaining line discount. A later void that would over-discount a line must be rejected until the manager records an offsetting adjustment.
- Round tax once per line on its remaining discounted basis using integer arithmetic, half up. A custom charge has its own stored basis and configured tax rate. Sum line taxes and charge taxes. Store discount and void values separately so the receipt explains the final quantity and basis.
- Bill total = remaining food basis + custom charge basis − discounts + tax. Balance = total − applied payments. Cash change = cash received − bill total. Only the applied amount counts as paid.
- Example in minor units: two units at 1,005, one voided, a 5-unit discount and 750 basis points tax give basis 1,000, tax 75 and total 1,075. A cash tender of 1,100 gives change 25.
- On settlement lock the order, check reviewed version, recompute and verify tender, insert payment and receipt, close the order and end its visit in one transaction. Store the receipt detail at that moment. A retry returns the original receipt. A later menu change or reprint cannot change it. An all-comped order may close with zero due and a zero-balance receipt.

### Operational queries

Build the main dashboard from orders, joining pre-aggregated bill and kitchen summaries by order ID. Joining raw order lines to raw adjustments or payments can multiply amounts. A ticket with 3 items still counts as one ticket. The waiting queue sorts queued tickets by queue_no. The active work list uses the ticket's start time. Table occupancy comes from the active visit, including visits with an empty order. A receipt lookup reads the saved receipt snapshot.
