# API and workflow contracts

All routes below use the /api prefix. Mutation routes that create orders, rounds, tickets, payments or adjustments require an Idempotency-Key. The API owns prices, actor identity, table membership and state. The browser submits item IDs, chosen options, quantities and notes. A server quote returned to the browser records what the customer reviewed. Expire it after a configured interval and recheck its prices, options and availability on submission.

### Routes

| Method and path | Actor | Result |
|---|---|---|
| GET /menu, GET /table-links/{locator} | Public | Current menu or safe table label and menu entry. No guest, bill or visit information is returned for a scan alone. |
| POST /staff/visits/{id}/rotate-code | Front of house | Issue a new short visit code for the current party. Return its plaintext once. |
| POST /visits/join | Seated guest | Exchange table locator and staff-issued visit code for a scoped guest session. Rate-limit failed attempts and reject expired or closed visits. |
| POST /quotes | Guest or staff | Validate a cart in pickup, preorder or existing-order context. Return priced lines, taxes, total, quote token and expiry. |
| POST /orders | Guest | Submit reviewed quote and guest contact for pickup or advance dine-in. Return an order number and private access through the caller's checkout session. Advance dine-in also gets an arrival code. |
| POST /staff/tables/{id}/seat | Front of house | Open a walk-in visit or attach a verified waiting preorder. Return the new visit code and shared order. Staff may issue a fresh code if the party loses it. Rotation prevents further joins with the old code. Reject occupied tables. For a sold-out preorder return affected lines and the review action. |
| POST /orders/{id}/revise-preorder | Front of house with guest agreement | Before seating only, void unavailable lines with reasons and record approved replacements against a fresh quote as a revision to the unreleased round. Preserve original snapshots and actor. Recompute and show the guest's revised bill. An empty preorder is cancelled. |
| GET /orders/{id} | Scoped guest or staff | Order and rounds, fulfillment states, total, balance and version. Return role-specific fields. |
| POST /orders/{id}/rounds | Joined table guest or front of house | Append one reviewed set of food items to an open order, return round, new ticket and updated bill. Pickup additions are staff-assisted. |
| POST /orders/{id}/adjustments | Authorized staff | Enter a reasoned void, line discount/comp, offset or custom charge. Return corrected bill and updated kitchen instructions if food quantities changed. |
| GET /staff/orders, GET /staff/tables, GET /kitchen/tickets | Authorized staff | Filtered dashboard, occupancy and ordered kitchen lanes. Support pagination for history. |
| POST /kitchen/tickets/{id}/transition | Kitchen or front of house according to role | Start, ready, serve or collect. Use conditional state transitions. Record actor and elapsed times. |
| POST /kitchen/tickets/{id}/acknowledge | Kitchen | Acknowledge a manager's correction or cancellation notice. Keep notices visible across reloads until acknowledged. |
| POST /orders/{id}/settle | Cashier | Verify reviewed total and version, record tender and issue one receipt. For pickup this is the **Collect and settle** action at the counter. |
| GET /orders/{id}/receipt | Cashier, manager, or authorized order guest | Retrieve immutable receipt for viewing or printing. On closing a table, guest visit credentials expire. Staff can then provide a printed receipt. |
| POST /orders/{id}/cancel | Authorized staff | Cancel an unpaid order with reason, propagate kitchen corrections and close the visit when required notices are acknowledged. |
| GET /staff/events | Authenticated staff | SSE invalidations scoped to permitted views. Always follow events by reading the authorized projection. |
| POST /staff/session, DELETE /staff/session | Staff | Start or end a named session. Disable inactive accounts. |
| POST /admin/deals, PATCH /admin/deals/{id} | Manager | Publish or edit a fixed-price bundle. Supply its name, included food in `description`, and price in minor units. Photo, availability, archive state, display order and tax are configurable. A single transaction saves the offer and the required zero-price inclusion shown on the kitchen ticket and receipt. |
| GET /admin/tables | Manager | Each table includes its label, locator and `menu_url`. The URL uses `PUBLIC_BASE_URL` and the table locator. The printed sign stays valid across visits until the locator is rotated. |
| POST/PATCH /admin/menu-items, /admin/categories, /admin/menu-options, /admin/tables, /admin/settings | Manager | Maintain configuration. For collections use POST to create and PATCH on the individual resource to edit. Offer QR rotation and reprint on each table. |

Issue a checkout session before the first write so a lost response can be retried under the same identity. An order number or a table label is never enough to read a bill. Validate request origin and CSRF tokens on browser writes. Give private routes and QR exchange responses private, no-store caching.

### Example of a second round

The server receives POST /orders/{id}/rounds with an Idempotency-Key and the reviewed quote. The scope and quote bind the cart to this order. Example response with illustrative identifiers and PKR amounts in minor units:

```json
{
  "order_number": "D-107",
  "order_version": 6,
  "round_number": 2,
  "ticket": {"queue_number": 43, "status": "queued"},
  "added": [{"name": "Fries", "quantity": 1, "unit_net_minor": 25000}],
  "bill": {"currency": "PKR", "total_minor": 155000, "balance_minor": 155000}
}
```

A successful new creation returns 201. A replay returns the saved status and body even if the order has since changed. Refresh the order for its latest version. Use 401 for expired sessions, 403 for a missing role, 404 for an inaccessible order, 409 for a conflict such as a closed visit or mismatched quote, and 422 for invalid inputs. Use stable error codes and actionable messages. Recover a submission with a lost response by resending the exact body and key.

### State and permission rules

| Object | Allowed behavior |
|---|---|
| Order | Waiting for seating → open on seating. Pickup and seated walk-ins start open. Open → closed on settlement or cancelled with the recorded reason. Waiting orders may be cancelled. |
| Ticket | Queued → preparing → ready → fulfilled. Use served for dine-in and collected for pickup in the UI. A fully voided ticket becomes cancelled. A partially voided ticket keeps its status with revised quantities. Completed food may be comped. |
| Kitchen summary | With any preparing ticket show Preparing. Otherwise, with any queued ticket show In queue. Flag individual ready rounds even while other rounds cook. If every outstanding ticket is ready, show Ready. If all noncancelled tickets are fulfilled, show Served or Collected. Show Awaiting first order on an empty visit. |
| Billing | Open and unpaid until checkout succeeds. Cashier reviews current version before collecting. The settlement transaction locks writes. A failed settlement leaves the tab open. Receipt and paid status appear together. Cash shortfalls are rejected. |
| Pickup handoff | Settle only when every noncancelled ticket is ready. Record pickup handoff and payment atomically. Kitchen marks ready. The pickup collect transition occurs only inside settlement. |
| Dine-in close | All active tickets must be fulfilled and all required correction notices acknowledged before settlement. Closing releases the table. Front of house may end a never-used visit through cancellation with reason. |
| Customer | Browse menu, submit pickup/preorder, view own tracking, or join the current table and add food. Joining a table exposes only the shared visit's order view. A seated preorder switches future write access to visit-scoped sessions. |
| Front of house | Seat parties, add menu items, serve ready dine-in rounds, void queued items with a reason, and cancel untouched orders. |
| Kitchen | Read food tickets, mark start/ready and acknowledge corrections. Cashier controls and contact numbers are omitted. |
| Cashier | Read bill, append menu items, settle and reprint. Manager additionally manages prices, fees, discounts, comps, late voids, operated-order cancellations and configuration. |

For cancellation after work has started, lock the order to further writes using a cancellation-pending stage, cancel queued/active tickets, and persist outstanding acknowledgement markers for the affected kitchen tickets in the same transaction. Finalize cancellation and table release when the last notice clears. Preserve the value of cancelled items for history. A fully cancelled order has zero collectible balance. Closed paid orders are immutable in this release. Handle post-payment refunds through the restaurant's existing process.

### Update delivery

Read a fresh snapshot when opening a dashboard, after reconnect, when a live event arrives and periodically as a fallback. Subscribe first and buffer invalidations during the initial read. Coalesce invalidations by order and apply snapshots only if their versions are current. Kitchen and table views refetch their lane or occupancy list after changes. Publish only committed events. A periodic snapshot also recovers a missed notification. Guest tracking polls its authorized order endpoint. If the server is unavailable, show last-updated time and keep unsent carts distinguishable from accepted orders.
