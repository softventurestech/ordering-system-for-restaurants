# Restaurant ordering website

## What the restaurant gets

A customer can order pickup from their phone, submit a dine-in order before arriving, or scan a QR code at their table and order there. Staff see every accepted order in one dashboard. Each pickup or table visit has one running bill. Every round of food has its own kitchen ticket, so a second order goes to the kitchen once and the cashier sees the updated total immediately.

**First-release assumptions.** One restaurant, one kitchen queue, guest checkout, one shared bill per table visit, and payment recorded by a cashier at pickup or after dining. The examples use PKR and Asia/Karachi. Currency, local time, opening hours and tax settings belong to restaurant configuration. Advance dine-in is a food preorder for a walk-in party. It promises neither a table nor a reservation time.

## Customer journeys

| Entry | Customer experience | Staff experience |
|---|---|---|
| Pickup | Choose available items and quantities, review the total, enter name and contact number, then confirm. See an order number and a private status page. | Order appears under Pickup and its first ticket enters the kitchen queue. Staff mark it ready, record payment and confirm collection. |
| Dine-in before arrival | Select Dine in, choose food, enter name and contact number, and submit. Confirmation says “Show this arrival code to staff. Cooking starts when you are seated.” | A waiting order appears immediately. Staff verify the code and seat the party at a free table. The first ticket then joins the queue. |
| QR at the table | Scan the printed QR to see the available menu and table label. Enter the short visit code supplied at seating once on each phone, review the cart and place an order. Choose **Add more items** for another round. | Staff open a visit when seating a walk-in or attach its preorder. All approved devices and staff use the same running order for that visit. |
| Staff-assisted ordering | Tell a server what to add. | Open the table or pickup order, choose **Add items**, check quantities and press **Send to kitchen**. A separately authorized custom charge, such as a service fee, appears only on the bill. |

### How orders move

```mermaid
flowchart TD
    A["Customer confirms cart"] --> B{"Order entry"}
    B -->|Pickup| C["Open pickup order"]
    B -->|Dine-in preorder| D["Wait for seating"]
    D --> E["Assign free table and open visit"]
    B -->|Table QR| F["Join active visit"]
    E --> G["Open table order"]
    F --> G
    G --> H["Queue new kitchen ticket"]
    C --> H
    H --> I["Prepare and fulfill ticket"]
    I --> J{"Another round?"}
    J -->|Yes| H
    J -->|No| K["Settle bill and close order"]
```

A guest can also add a round while a previous ticket is still cooking. An empty table visit may show on the table map before anyone orders. A cart is local to each guest until submission. A shared tab shows purchased items and totals, while staff-only notes and guest contact details stay private.

## What the screens must show

| Screen | Required information and actions |
|---|---|
| Menu and cart | Categories, names, descriptions, prices, available options, quantities, item notes, sold-out state, service mode and total before submission. Hide archived items. Disable sold-out items. Show what changed if availability or price changes during checkout. |
| Confirmation and tracking | Order number, pickup or table, current stage, rounds with quantities and status, bill total, and last refresh time. At a table offer Add more items and View bill. An uncertain submission has a checking state and a safe retry. |
| Staff overview | Tabs for waiting to be seated, active, ready, and closed. One row per order with number, mode, table or pickup name, time, oldest outstanding ticket age, outstanding rounds, bill total and payment state. Filter by mode, table, order number and status. Keep earlier orders searchable by local date. |
| Table map | Table label, available or occupied, visit start, running total and open order. Seat a walk-in, seat a preorder, show the visit code, open the tab, and release an empty visit. |
| Kitchen display | One card per ticket, showing queue position, order/table, round number, item quantities, options, notes and elapsed time. New rounds are visibly labeled. Start, mark ready and acknowledge cancellations. Staff mark served or collected at handoff. |
| Order detail and till | Timeline of every round, staff additions, voids and charges. Show item prices, subtotal, discounts, taxes, total, tender status and receipt. Actions depend on role and order state. |
| Menu and settings | Manager maintains categories, items, options, prices, availability, opening hours, table labels, printed QR links and billing configuration. Changes apply prospectively. |

Use a mobile-first guest menu with a persistent cart button and large quantity controls. In a busy dining room, a server must be able to read the table number and ticket age without relying on color. Dashboards indicate when their connection is stale and refresh from the server before confirming a write.

## Worked shift example

Illustrative prices in PKR. For this example, tax and fees are zero.

| Time | Action at Table 7 | Kitchen queue | Running bill |
|---|---|---|---:|
| 7:10 pm | Guest orders 2 chicken burgers at 650 each | Ticket 41, Table 7, round 1, 2 burgers | 1,300 |
| 7:11 pm | Another customer places pickup order 82 | Ticket 42, pickup 82 | 1,300 |
| 7:13 pm | Server adds 1 fries at 250 to Table 7 | Ticket 43, Table 7, round 2, fries only, behind ticket 42 | 1,550 |
| 7:16 pm | Guest adds 2 waters at 80 each from the QR menu | Ticket 44, Table 7, round 3, 2 waters | 1,710 |
| 7:30 pm | All rounds served. Cashier receives 2,000 cash. | No new ticket | Receipt 1,710, change 290 |

Throughout the example the dashboard shows one Table 7 order with three rounds. If the guest double-taps the final submission, the original result returns. If the guest and server submit two different additions at once, both appear with distinct round numbers.

## Operating rules

- **Queue.** A ticket joins at kitchen release time. The default waiting lane is first in, first out across pickup and dine-in. Parallel preparation is allowed. Started tickets stay in progress while new tickets wait. Ready and fulfilled tickets leave the waiting lane. A preorder awaiting seating has no queue position.
- **Additions.** Send only newly confirmed food to the kitchen. Accepted units keep the item name, options, price and tax basis agreed upon at submission. If an addition commits while the cashier is reviewing the bill, the cashier must review the new total. A settled bill is locked.
- **Availability.** Recheck menu and restaurant status on every food submission. A cart with unavailable food or a changed quote returns for review with no partial charge. A preorder that cannot be fulfilled at seating goes to staff review before release.
- **Corrections.** Staff can void an unstarted line with a reason. Once work starts, manager approval and a visible kitchen notice are required. Preserve the original and adjustment. Prepared food can be recorded as waste or comped without accidentally requesting it again.
- **Billing.** Keep kitchen progress and money status independent. Ready describes food. Paid describes the bill. Submitting or serving another round updates the same order. Print or download the final receipt and reprint the same receipt number when needed.
- **Table turnover.** Close the visit after fulfillment and settlement, revoke its guest access and release the table. The printed QR works for the next party with a fresh visit code. Manager cancellation of an unpaid order releases its visit after kitchen changes are acknowledged.
- **Recovery.** If the network drops, preserve the cart, mark the submission pending and query the original request on reconnect. Show “Order received” only after the server confirms it. Dashboards reload committed state after a disconnect.

## Implementation package

| File | Use it for |
|---|---|
| [TECH-STACK.md](docs/TECH-STACK.md) | Technology choices, service layout, local development and deployment |
| [POSTGRESQL.md](docs/POSTGRESQL.md) | Tables, keys, invariants, queue allocation, pricing and transactions |
| [API-AND-STATES.md](docs/API-AND-STATES.md) | Endpoint contracts, staff permissions, transitions and live updates |
| [AGENTS.md](AGENTS.md) | Repository instructions and implementation order for coding agents |
| [ACCEPTANCE.md](docs/ACCEPTANCE.md) | End-to-end scenarios the restaurant can test before launch |
