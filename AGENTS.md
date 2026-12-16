# Instructions for coding agents

Build the restaurant ordering website described in [RESTAURANT-SPEC.md](RESTAURANT-SPEC.md). Read the [stack](docs/TECH-STACK.md), [PostgreSQL model](docs/POSTGRESQL.md), [API contracts](docs/API-AND-STATES.md) and [acceptance scenarios](docs/ACCEPTANCE.md) before changing a workflow.

### Work sequence and handoffs

| Stage | Agent responsibility | Deliverable and exit check |
|---|---|---|
| 1. Domain and persistence | Backend/data | Create migrations, roles, seed menu, table visits, orders, pricing and ticket-release service. Demonstrate a migration from empty PostgreSQL and two simultaneous independent additions. |
| 2. Order entry | Guest frontend and backend | Ship pickup, advance dine-in, staff seating and QR ordering against the real API. Demonstrate tracking and safe retry from a phone-size browser. |
| 3. Service operations | Staff frontend and backend | Ship overview, table map, manual additions, kitchen queue and correction acknowledgements. Demonstrate a new round appearing on a second device while the original round stays in progress. |
| 4. Billing | Cashier frontend and backend | Ship adjustments, settlement, receipt and table release. Demonstrate tender, change, rounding, duplicate settlement and stale-bill conflict cases. |
| 5. Release | QA and deployment | Execute the acceptance matrix, test a backup restore and verify permissions, QR printouts, menu availability and receipts with restaurant staff. |

These responsibilities can be carried out by a single coding agent in sequence. For each handoff describe changed routes, schema migrations, commands actually run, test results and outstanding decisions. Keep UI and generated API types aligned with the backend contract.

### Rules for changes

1. Route guest and staff additions through one domain operation and one pricing calculation. Keep HTTP handlers thin. Derive displayed money from the server response.
2. Every accepted kitchen round has a unique number on its order. Enqueue the delta once. A fee or price correction must never enqueue food.
3. Use PostgreSQL migrations and constraints for uniqueness and a transaction for multi-record commands. Run concurrency cases against PostgreSQL using independent connections.
4. The order row and the kitchen card represent different units of work. The dashboard lists orders, the kitchen lists tickets, and the receipt presents all accepted rounds with adjustments.
5. Enforce roles and visit ownership in the backend. Test the same endpoint with an allowed and a disallowed actor. Keep access codes, tokens, passwords and payment details out of fixtures used outside development and out of logs.
6. Preserve exact item, price, option, rate, actor and timing history. Make corrections explicit. Render untrusted item notes as text.
7. Make uncertain submissions recoverable. Reuse the original key for a retry. Create a fresh key for an intentional extra round, even when its contents match a previous one.
8. Run the closest unit, integration and browser checks after changes. Ship updated migrations, contract examples and acceptance cases with changes to billing, permissions or state transitions.

### Completion gate

On a seeded installation, a guest must be able to scan a QR, join a seated visit, order food, and see a staff-added item on the same bill. A second terminal must see only the new kitchen work. The cashier must be able to settle the exact total, reprint the receipt and seat a new party without revealing the previous bill. Repeat the equivalent pickup and preorder paths before calling the release complete.
