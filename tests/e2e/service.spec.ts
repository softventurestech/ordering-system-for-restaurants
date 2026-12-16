import { test, expect, type Page, type Browser } from "@playwright/test";

test("manager edits the illustrated menu and the guest sees the saved item", async ({
  browser,
}) => {
  const manager = await login(browser, "manager"),
    guest = await phone(browser);
  await manager.getByRole("button", { name: "Menu", exact: true }).click();
  const classic = manager.locator(".food-card").filter({
    has: manager.getByRole("heading", { name: "Classic Smash", exact: true }),
  });
  await expect(
    classic.getByRole("img", { name: "Classic Smash" }),
  ).toBeVisible();
  await manager.getByRole("button", { name: "Add menu item" }).click();
  let dialog = manager.getByRole("dialog");
  await dialog.getByLabel("Name", { exact: true }).fill("Lunch special");
  await dialog
    .getByRole("combobox", { name: "Category", exact: true })
    .selectOption({ label: "Burgers" });
  await dialog.getByLabel("Price (PKR)", { exact: true }).fill("735.50");
  await dialog
    .getByLabel("Description", { exact: true })
    .fill("With house pickles");
  await dialog.getByRole("button", { name: "Use photo classic.jpg" }).click();
  await dialog.getByRole("button", { name: "Save changes" }).click();
  await manager.getByLabel("Search menu items").fill("Lunch special");
  const card = manager.locator(".food-card");
  await expect(card).toHaveCount(1);
  await expect(card).toContainText("PKR 735.5");
  await guest.goto("/");
  const live = guest.locator(".food-card").filter({
    has: guest.getByRole("heading", { name: "Lunch special", exact: true }),
  });
  await expect(live).toContainText("With house pickles");
  await expect(live.locator("img")).toHaveAttribute("src", "/food/classic.jpg");
  await expect(live).toContainText("PKR 735.5");
  await card
    .getByRole("button", { name: "Edit Lunch special", exact: true })
    .click();
  dialog = manager.getByRole("dialog");
  await dialog.getByLabel("Available to order").uncheck();
  await dialog.getByRole("button", { name: "Save changes" }).click();
  await expect(card).toContainText("Sold out");
  await guest.reload();
  await expect(
    live.getByRole("button", { name: "Add Lunch special" }),
  ).toBeDisabled();
  await Promise.all([manager, guest].map((p) => p.context().close()));
});
const origin = process.env.E2E_ORIGIN || "http://localhost:3051";
test("manager publishes a fixed-price deal and kitchen receives the included food", async ({
  browser,
}) => {
  const manager = await login(browser, "manager"),
    guest = await phone(browser);
  await manager.getByRole("button", { name: "Menu", exact: true }).click();
  await manager.getByRole("button", { name: "Deals", exact: true }).click();
  await manager.getByRole("button", { name: "Add deal", exact: true }).click();
  const form = manager.getByRole("dialog");
  await form.getByLabel("Name", { exact: true }).fill("Weekend grill box");
  await form
    .getByLabel("What's included")
    .fill("Two beef sliders, fries and mint lime fizz.");
  await form.getByLabel("Price (PKR)").fill("950");
  await form.getByRole("button", { name: "Save changes" }).click();
  await expect(
    manager.getByRole("heading", { name: "Weekend grill box" }),
  ).toBeVisible();
  await guest.goto("/");
  await guest.getByRole("button", { name: "Next menu highlight" }).click();
  await guest.getByRole("link", { name: "See best deals" }).click();
  await cart(guest, "Weekend grill box");
  await expect(guest.getByRole("dialog")).toContainText("PKR 950");
  await checkout(guest);
  await expect(guest).toHaveURL(/\/track\//);
  await expect(guest.getByText("1 × Weekend grill box")).toBeVisible();
  await manager.getByRole("button", { name: "Kitchen", exact: true }).click();
  const ticket = manager
    .locator("section.ticket")
    .filter({ hasText: "Weekend grill box" });
  await expect(ticket).toContainText(
    "Two beef sliders, fries and mint lime fizz.",
  );
  await Promise.all([manager, guest].map((p) => p.context().close()));
});
async function login(browser: Browser, role: string) {
  const ctx = await browser.newContext({ baseURL: origin });
  const p = await ctx.newPage();
  await p.goto("/staff");
  await p.getByLabel("Username").fill(role);
  await p
    .getByLabel("Password", { exact: true })
    .fill(process.env.E2E_PASSWORD!);
  await p.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    p.getByRole("heading", { name: "Service workspace" }),
  ).toBeVisible();
  return p;
}
async function cart(page: Page, name: string) {
  await page.getByRole("button", { name: "Add " + name, exact: true }).click();
  await page.getByRole("button", { name: "Add to bag", exact: true }).click();
  await page.getByRole("button", { name: "My bag" }).click();
}
async function checkout(p: Page) {
  await p.getByLabel("Your name").fill("Browser guest");
  await p.getByLabel("Contact number").fill("000000");
  await p.getByRole("button", { name: "Place order", exact: true }).click();
}
async function ticket(k: Page, queue: number) {
  const card = k
    .locator("section.ticket")
    .filter({ hasText: new RegExp("Ticket " + queue + " ·") });
  await card.getByRole("button", { name: "Start preparing" }).click();
  await card.getByRole("button", { name: "Mark ready" }).click();
  return card;
}
async function staffRead(p: Page, path: string) {
  return p.evaluate(async (path) => {
    const r = await fetch("/api" + path, {
      headers: { "x-interface": "staff" },
    });
    if (!r.ok) throw new Error(String(r.status));
    return r.json();
  }, path);
}
async function getQueue(k: Page, oid: string, round = 1) {
  const list = await staffRead(k, "/kitchen/tickets");
  return list.find(
    (x: { order_id: string; round_no: number }) =>
      x.order_id === oid && x.round_no === round,
  ).queue_no as number;
}
async function till(p: Page, oid: string, pickup = false) {
  await p.goto("/staff?order=" + oid);
  await p
    .getByRole("button", {
      name: pickup ? "Collect and settle" : "Settle bill",
      exact: true,
    })
    .click();
  await p.getByRole("button", { name: "Confirm settlement" }).click();
  await expect(p.getByRole("heading", { name: /Receipt #/ })).toBeVisible();
  const r = await p.getByRole("heading", { name: /Receipt #/ }).textContent();
  await p.reload();
  await expect(p.getByRole("heading", { name: r! })).toBeVisible();
  await p.emulateMedia({ media: "print" });
  await expect(p.getByRole("button", { name: "Print receipt" })).toBeHidden();
  await p.emulateMedia({ media: "screen" });
}
async function phone(browser: Browser) {
  const ctx = await browser.newContext({
    baseURL: origin,
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
  });
  return ctx.newPage();
}
test("mobile pickup recovers a lost response, reaches ready, settles and reprints", async ({
  browser,
}) => {
  const p = await phone(browser);
  await p.goto("/");
  await p.getByRole("button", { name: "Sides", exact: true }).click();
  await expect(
    p.getByRole("heading", { name: "Parmesan Fries" }),
  ).toBeVisible();
  await p.getByRole("button", { name: "All items", exact: true }).click();
  await cart(p, "Crispy Chicken");
  let once = true;
  await p.route("**/api/orders", async (route) => {
    if (once) {
      once = false;
      await route.fetch();
      await route.abort("failed");
    } else await route.continue();
  });
  await checkout(p);
  await p.getByRole("button", { name: "Retry original submission" }).click();
  await expect(p).toHaveURL(/\/track\//);
  const oid = new URL(p.url()).pathname.split("/").pop()!;
  await p.reload();
  await expect(p.getByText("1 × Crispy Chicken")).toBeVisible();
  const k = await login(browser, "kitchen");
  await ticket(k, await getQueue(k, oid));
  await expect(
    p.getByRole("heading", { name: "Ready", exact: true }),
  ).toBeVisible();
  const c = await login(browser, "cashier");
  await till(c, oid, true);
  await expect(p.getByRole("heading", { name: "Collected" })).toBeVisible();
  await c.context().close();
  await k.context().close();
  await p.context().close();
});
test("QR visit, two screens, staff addition, offline recovery and table turnover", async ({
  browser,
}) => {
  const w = await login(browser, "foh"),
    m = await login(browser, "manager"),
    k = await login(browser, "kitchen");
  await m.getByRole("button", { name: "Tables", exact: true }).click();
  const { default: sharp } = await import("sharp");
  const { default: decodeQr } = await import("jsqr");
  const links = new Map<string, string>();
  for (const label of ["Table 7", "Table 8"]) {
    await m.getByRole("button", { name: "View QR code for " + label }).click();
    await m.emulateMedia({ media: "print" });
    const png = await m
      .getByRole("img", { name: "Ordering QR for " + label })
      .screenshot();
    const { data, info } = await sharp(png)
      .ensureAlpha()
      .raw()
      .toBuffer({ resolveWithObject: true });
    const decoded = decodeQr(
      new Uint8ClampedArray(data),
      info.width,
      info.height,
    );
    if (!decoded || new URL(decoded.data).origin !== origin)
      throw new Error(
        "Printed table code did not decode to the restaurant origin",
      );
    links.set(label, decoded.data);
    await m.emulateMedia({ media: "screen" });
    await m
      .getByRole("dialog")
      .getByRole("button", { name: "Close", exact: true })
      .click();
  }
  const p = await phone(browser);
  await m.getByRole("button", { name: "Orders", exact: true }).click();
  await p.goto(links.get("Table 7")!);
  await expect(p.getByRole("button", { name: "Join table" })).toBeVisible();
  await w.getByRole("button", { name: "Tables", exact: true }).click();
  const tile = w
    .locator("section.panel")
    .filter({ has: w.getByRole("heading", { name: "Table 7", exact: true }) });
  await tile.getByRole("button", { name: "Seat walk-in" }).click();
  const code = await w.locator("dialog h2.tracking-widest").innerText();
  await w.getByRole("button", { name: "Done", exact: true }).click();
  await p.getByRole("button", { name: "Join table" }).click();
  await p.getByLabel("Visit code").fill(code);
  await p
    .getByRole("dialog")
    .getByRole("button", { name: "Join table" })
    .click();
  await expect(p.getByRole("dialog")).toHaveCount(0);
  await cart(p, "Crispy Chicken");
  await p.getByRole("button", { name: "Send to kitchen" }).click();
  await expect(p).toHaveURL(/\/track\//);
  const oid = new URL(p.url()).pathname.split("/").pop()!;
  const orderNumber = await p
    .getByRole("heading", { level: 1, name: /D-/ })
    .innerText();
  const dashboardOrder = m
    .locator(".work-row")
    .filter({ hasText: orderNumber });
  await expect(dashboardOrder).toHaveCount(1);
  await expect(
    dashboardOrder.getByText("Table 7", { exact: true }),
  ).toBeVisible();
  await expect(dashboardOrder).toContainText("1 outstanding");
  const q = await getQueue(k, oid);
  const card = k
    .locator("section.ticket")
    .filter({ hasText: "Ticket " + q + " ·" });
  await card.getByRole("button", { name: "Start preparing" }).click();
  await expect(card.getByRole("button", { name: "Mark ready" })).toBeVisible();
  await p.context().setOffline(true);
  await k.context().setOffline(true);
  await tile.getByRole("button", { name: "Open tab" }).click();
  await w.getByRole("link", { name: "Add items" }).click();
  await cart(w, "Parmesan Fries");
  await w.getByRole("button", { name: "Send to kitchen" }).click();
  await expect(
    w.getByRole("dialog").getByText("1 × Parmesan Fries"),
  ).toBeVisible();
  await expect(
    p.getByRole("alert").filter({ hasText: "Updates paused" }),
  ).toBeVisible();
  await expect(k.getByRole("status")).toContainText("Connection stale");
  await p.context().setOffline(false);
  await k.context().setOffline(false);
  await expect(p.getByText("1 × Parmesan Fries")).toBeVisible();
  const second = k.locator("section.ticket").filter({ hasText: "New round 2" });
  await expect(second).toContainText("Parmesan Fries");
  await expect(dashboardOrder).toHaveCount(1);
  await expect(dashboardOrder).toContainText("2 outstanding");
  await expect(second).not.toContainText("Crispy Chicken");
  await expect(card.getByRole("button", { name: "Mark ready" })).toBeVisible();
  await card.getByRole("button", { name: "Mark ready" }).click();
  await ticket(k, await getQueue(k, oid, 2));
  await w.getByRole("button", { name: "Serve round 1" }).click();
  await w.getByRole("button", { name: "Serve round 2" }).click();
  await expect(w.getByRole("button", { name: "Serve round 2" })).toHaveCount(0);
  await till(m, oid);
  await w.getByRole("button", { name: "Close", exact: true }).click();
  await w.getByRole("button", { name: "Tables", exact: true }).click();
  await expect(
    tile.getByRole("button", { name: "Seat walk-in" }),
  ).toBeVisible();
  await tile.getByRole("button", { name: "Seat walk-in" }).click();
  await expect(w.getByRole("dialog", { name: "Visit code" })).toBeVisible();
  const bad = await p.request.get("/api/orders/" + oid);
  expect([401, 404]).toContain(bad.status());
  await Promise.all([w, m, k, p].map((x) => x.context().close()));
});
test("advance dine-in waits for arrival and releases the reviewed round on seating", async ({
  browser,
}) => {
  const p = await phone(browser);
  await p.goto("/");
  await p.getByRole("button", { name: "Dine-in", exact: true }).click();
  await cart(p, "Classic Smash");
  await checkout(p);
  await expect(p).toHaveURL(/\/track\//);
  const oid = new URL(p.url()).pathname.split("/").pop()!,
    code = await p
      .locator("p")
      .filter({ hasText: "Show this arrival code" })
      .locator("b")
      .innerText();
  const w = await login(browser, "foh"),
    k = await login(browser, "kitchen");
  expect(
    (await staffRead(k, "/kitchen/tickets")).some(
      (t: { order_id: string }) => t.order_id === oid,
    ),
  ).toBeFalsy();
  await w.goto("/staff?order=" + oid);
  await w.getByRole("button", { name: "Seat preorder" }).click();
  await w.getByLabel("Available table").selectOption({ label: "Table 8" });
  await w.getByLabel("Arrival code").fill(code);
  await w.getByRole("button", { name: "Confirm seat", exact: true }).click();
  await w.getByRole("button", { name: "Done", exact: true }).click();
  await ticket(k, await getQueue(k, oid));
  await w.getByRole("button", { name: "Serve round 1" }).click();
  const c = await login(browser, "cashier");
  await till(c, oid);
  await Promise.all([c, k, w, p].map((x) => x.context().close()));
});
