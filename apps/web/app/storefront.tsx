"use client";
import { useState, useEffect, useRef } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Search,
  Plus,
  Minus,
  ShoppingBag,
  Utensils,
  Flame,
  Beef,
  IceCreamBowl,
  CupSoda,
  LayoutGrid,
  PackageOpen,
  ClipboardList,
  ChevronRight,
  Check,
  Clock,
  Trash2,
  X,
  Menu as Fries,
} from "lucide-react";
import {
  api,
  send,
  session,
  stored,
  money,
  errorText,
  ApiError,
  quoteCart,
  type Menu,
  type Item,
  type Quote,
  type Session,
  type CartEntry,
  type Accepted,
  type Order,
} from "../lib/client";
import MenuCard from "../lib/menu-card";
import MenuHero from "./menu-hero";
import { dealCategory } from "../lib/deals";
import { Header, Footer, Modal } from "../lib/ui";
type History = { id: string; number: string; arrival?: string };
type Pending = { path: string; body: Record<string, unknown>; key: string };
type Dialog = "bag" | "item" | "track" | "join" | null;
const icons: Record<string, typeof Flame> = {
  Burgers: Beef,
  Sides: Fries,
  Shakes: IceCreamBowl,
  Drinks: CupSoda,
  "Main course": Utensils,
  Sliders: Beef,
};
export default function Storefront({ initial }: { initial: Menu | null }) {
  const [menu, setMenu] = useState(initial),
    [s, setSession] = useState<Session | null>(null),
    [mode, setMode] = useState<"pickup" | "dine_in">("pickup");
  const [target, setTarget] = useState(""),
    [label, setLabel] = useState(""),
    [loc, setLoc] = useState(""),
    [cart, setCart] = useState<CartEntry[]>([]);
  const [category, setCat] = useState("All items"),
    [query, setQuery] = useState(""),
    [dialog, setDialog] = useState<Dialog>(null),
    [item, setItem] = useState<Item | null>(null);
  const [qty, setQty] = useState(1),
    [notes, setNotes] = useState(""),
    [opts, setOpts] = useState<string[]>([]),
    [quote, setQuote] = useState<Quote | null>(null);
  const [error, setError] = useState(""),
    [startupError, setStartupError] = useState(""),
    [busy, setBusy] = useState(false),
    [pending, setPending] = useState<Pending | null>(null),
    [loaded, setLoaded] = useState(false);
  const [name, setName] = useState(""),
    [phone, setPhone] = useState(""),
    [code, setCode] = useState(""),
    [history, setHistory] = useState<History[]>([]),
    [revision, setRevision] = useState(false);
  const lock = useRef(false),
    ctx = useRef(""),
    recoverOnLoad = useRef(false),
    [reload, setReload] = useState(0),
    [quoteRefresh, refreshQuote] = useState(0);
  useEffect(() => {
    let live = true;
    async function load() {
      const params = new URLSearchParams(location.search),
        staff = params.get("staff") === "1",
        locator = params.get("table") || "";
      const [data, ss] = await Promise.all([
        api<Menu>("/menu"),
        session(staff),
      ]);
      let id = staff ? params.get("order") || "" : ss.table_order || "",
        table = "",
        serviceMode: "pickup" | "dine_in" = "pickup";
      if (locator) {
        const t = await api<{ label: string }>(
          "/table-links/" + encodeURIComponent(locator),
        );
        table = t.label;
        serviceMode = "dine_in";
      }
      if (id) {
        const order = await api<Order>("/orders/" + id, {}, staff);
        serviceMode = order.mode as typeof serviceMode;
        table = order.table || order.order_number;
        if (
          locator &&
          order.table !==
            (
              await api<{ label: string }>(
                "/table-links/" + encodeURIComponent(locator),
              )
            ).label
        ) {
          id = "";
          table = (
            await api<{ label: string }>(
              "/table-links/" + encodeURIComponent(locator),
            )
          ).label;
        }
      }
      if (!live) return;
      ctx.current =
        "bag:" +
        (staff ? ss.username + ":" : "") +
        (id || locator || "checkout");
      const saved = stored<CartEntry[]>(ctx.current, []),
        waiting = stored<Pending | null>(ctx.current + ":pending", null);
      setMenu(data);
      setSession(ss);
      setTarget(id);
      setLabel(table);
      setMode(
        id || locator
          ? serviceMode
          : stored<"pickup" | "dine_in">("service-mode", "pickup"),
      );
      setLoc(locator);
      setCart(saved);
      setPending(waiting);
      setRevision(params.get("revise") === "1");
      setHistory(JSON.parse(sessionStorage.getItem("orders") || "[]"));
      setLoaded(true);
      setStartupError("");
      if (waiting) {
        recoverOnLoad.current = true;
        setDialog("bag");
      }
    }
    load().catch((e) => {
      if (live) setStartupError(errorText(e));
    });
    return () => {
      live = false;
    };
  }, [reload]);
  useEffect(() => {
    if (loaded) localStorage.setItem(ctx.current, JSON.stringify(cart));
  }, [cart, loaded]);
  useEffect(() => {
    let valid = true;
    setQuote(null);
    if (!s || !cart.length || !loaded || pending) return;
    const tick = setTimeout(async () => {
      try {
        const q = await quoteCart(
          {
            mode,
            order_id: target || null,
            lines: cart.map(({ key, ...l }) => l),
          },
          s,
        );
        if (valid) {
          setQuote(q);
          setError("");
        }
      } catch (e) {
        if (valid) setError(errorText(e));
      }
    }, 140);
    return () => {
      valid = false;
      clearTimeout(tick);
    };
  }, [cart, mode, s, target, loaded, pending, quoteRefresh]);
  const currency = menu?.settings.currency || "PKR",
    scale = menu?.settings.scale ?? 2,
    fmt = (n: number) => money(n, currency, scale);
  const count = cart.reduce((n, x) => n + x.quantity, 0);
  function openItem(i: Item) {
    setError("");
    setItem(i);
    setQty(1);
    setNotes("");
    setOpts(
      i.category_id === dealCategory
        ? i.options.filter((o) => o.available).map((o) => o.id)
        : [],
    );
    setDialog("item");
  }
  function add() {
    if (!item) return;
    const same = cart.find(
      (x) =>
        x.item_id === item.id &&
        x.notes === notes &&
        String([...x.options].sort()) === String([...opts].sort()),
    );
    if (same && same.quantity + qty > 99) {
      setError("The maximum quantity per line is 99.");
      return;
    }
    setCart(
      same
        ? cart.map((x) =>
            x.key === same.key ? { ...x, quantity: x.quantity + qty } : x,
          )
        : [
            ...cart,
            {
              key: crypto.randomUUID(),
              item_id: item.id,
              quantity: qty,
              notes,
              options: opts,
            },
          ],
    );
    setDialog(null);
  }
  function change(key: string, d: number) {
    setCart(
      cart
        .map((x) =>
          x.key === key ? { ...x, quantity: Math.min(99, x.quantity + d) } : x,
        )
        .filter((x) => x.quantity > 0),
    );
  }
  async function confirm() {
    if (!s || lock.current || (!pending && !quote)) return;
    if (loc && !target) {
      setDialog("join");
      return;
    }
    if (revision && quote) {
      sessionStorage.setItem("revision:" + target, quote.quote);
      location.assign("/staff?order=" + target);
      return;
    }
    lock.current = true;
    setBusy(true);
    setError("");
    const req = pending || {
      path: target ? "/orders/" + target + "/rounds" : "/orders",
      body: target
        ? { quote: quote!.quote }
        : { quote: quote!.quote, name, contact: phone },
      key: crypto.randomUUID(),
    };
    localStorage.setItem(ctx.current + ":pending", JSON.stringify(req));
    setPending(req);
    try {
      const res = await send<Accepted>(req.path, req.body, s, req.key);
      localStorage.removeItem(ctx.current + ":pending");
      localStorage.removeItem(ctx.current);
      const entries = [
        { id: res.id, number: res.order_number, arrival: res.arrival_code },
        ...history.filter((x) => x.id !== res.id),
      ].slice(0, 12);
      if (s.role === "guest")
        sessionStorage.setItem("orders", JSON.stringify(entries));
      location.assign(
        s.role === "guest" ? "/track/" + res.id : "/staff?order=" + res.id,
      );
    } catch (e) {
      if (e instanceof ApiError && e.status < 500) {
        setPending(null);
        localStorage.removeItem(ctx.current + ":pending");
        setReload((x) => x + 1);
      }
      setError(errorText(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  useEffect(() => {
    if (!pending || !s) return;
    const recover = () => {
      if (!lock.current) void confirm();
    };
    if (recoverOnLoad.current) {
      recoverOnLoad.current = false;
      recover();
    }
    window.addEventListener("online", recover);
    return () => window.removeEventListener("online", recover);
  }, [pending, s]);
  async function join() {
    if (!s) return;
    setBusy(true);
    setError("");
    try {
      const result = await send<{ order_id: string }>(
        "/visits/join",
        { locator: loc, code },
        s,
      );
      const next = "bag:" + result.order_id;
      const previous = ctx.current;
      const joinedCart = cart.length ? cart : stored<CartEntry[]>(next, []);
      ctx.current = next;
      localStorage.setItem(next, JSON.stringify(joinedCart));
      if (previous !== next) localStorage.removeItem(previous);
      setTarget(result.order_id);
      setSession({ ...s, table_order: result.order_id });
      setCart(joinedCart);
      setCode("");
      setDialog(joinedCart.length ? "bag" : null);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  const items = (menu?.items || []).filter(
    (i) =>
      (category === "All items" || i.category_id === category) &&
      (i.name + " " + i.description)
        .toLowerCase()
        .includes(query.toLowerCase()),
  );
  function browse(id: string) {
    setCat(id);
    setQuery("");
  }
  const groups = (menu?.categories || [])
    .map((c) => ({ ...c, items: items.filter((i) => i.category_id === c.id) }))
    .filter((c) => c.items.length);
  return (
    <>
      <Header
        count={count}
        onBag={() => setDialog("bag")}
        onTrack={() => setDialog("track")}
      />
      <main className="wrap restaurant-menu">
        {!loc && !target && <MenuHero menu={menu} browse={browse} />}
        {startupError && (
          <div className="alert" role="alert">
            {startupError}{" "}
            <button onClick={() => setReload((x) => x + 1)}>Reconnect</button>
          </div>
        )}
        <section id="menu" className="menu-section">
          <div className="menu-title">
            <div className="title-group">
              <span className="section-rule" />
              <h2>Our menu</h2>
            </div>
            <div className="mode-wrap">
              {label ? (
                <>
                  <b>{label}</b>
                  {loc && !target && (
                    <button
                      className="primary small"
                      onClick={() => setDialog("join")}
                    >
                      Join table
                    </button>
                  )}
                  {s?.role !== "guest" && (
                    <a href="/staff">Staff workspace ↗</a>
                  )}
                </>
              ) : (
                <>
                  <span className="mode-label">Ordering for</span>
                  <div className="segmented">
                    {(["pickup", "dine_in"] as const).map((m) => (
                      <button
                        key={m}
                        aria-pressed={mode === m}
                        className={mode === m ? "selected" : ""}
                        onClick={() => {
                          if (!pending) {
                            localStorage.setItem(
                              "service-mode",
                              JSON.stringify(m),
                            );
                            setMode(m);
                          }
                        }}
                      >
                        {m === "pickup" ? (
                          <ShoppingBag size={16} />
                        ) : (
                          <Utensils size={16} />
                        )}{" "}
                        {m === "pickup" ? "Pickup" : "Dine-in"}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>
          </div>
          {mode === "dine_in" && !target && !loc && (
            <p className="mode-help">
              Preorder for a walk-in visit. Cooking starts when staff seat your
              party.
            </p>
          )}
          <div className="filters">
            <div className="chips">
              <button
                className={category === "All items" ? "chip active" : "chip"}
                onClick={() => setCat("All items")}
              >
                <LayoutGrid size={16} /> All items
              </button>
              {menu?.categories.map((c) => {
                const Icon = icons[c.name] || Flame;
                return (
                  <button
                    key={c.id}
                    className={category === c.id ? "chip active" : "chip"}
                    onClick={() => setCat(c.id)}
                  >
                    <Icon size={17} />
                    {c.name}
                  </button>
                );
              })}
            </div>
            <label className="search">
              <Search size={17} />
              <input
                placeholder="Search menu..."
                aria-label="Search menu"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              {query && (
                <button aria-label="Clear search" onClick={() => setQuery("")}>
                  <X size={14} />
                </button>
              )}
            </label>
          </div>
          {groups.map((group) => (
            <section
              key={group.id}
              className={
                "menu-group" +
                (group.id === dealCategory ? " featured-deals" : "")
              }
            >
              <div className="group-heading">
                <h2>{group.name}</h2>
                <span />
                <small>
                  {group.items.length}{" "}
                  {group.items.length === 1 ? "item" : "items"}
                </small>
              </div>
              <div className="food-grid">
                {group.items.map((i, index) => (
                  <MenuCard
                    key={i.id}
                    name={i.name}
                    image={i.image}
                    description={i.description}
                    category={
                      menu?.categories.find((c) => c.id === i.category_id)
                        ?.name || ""
                    }
                    price={fmt(i.price)}
                    eager={group.id === groups[0].id && index < 3}
                    disabled={!i.available || !!pending}
                    photoLabel={"Customize " + i.name}
                    onSelect={() => openItem(i)}
                    action={
                      <button
                        className="add"
                        disabled={
                          !menu?.open || !i.available || !!pending || !s
                        }
                        onClick={() => openItem(i)}
                        aria-label={"Add " + i.name}
                      >
                        <Plus size={17} />
                        {i.available ? "Add" : "Sold out"}
                      </button>
                    }
                  />
                ))}
              </div>
            </section>
          ))}
          {menu && !items.length && (
            <div className="empty">
              <Search />
              <h3>No matching items</h3>
              <button
                onClick={() => {
                  setQuery("");
                  setCat("All items");
                }}
              >
                Clear filters
              </button>
            </div>
          )}
        </section>
      </main>
      <Footer
        categories={menu?.categories || []}
        featured={menu?.items.find(
          (i) => i.category_id === dealCategory && i.available && i.image,
        )}
        browse={browse}
        onTrack={() => setDialog("track")}
      />
      {count > 0 && !dialog && (
        <button className="float-bag" onClick={() => setDialog("bag")}>
          <ShoppingBag size={18} />
          {count} {count === 1 ? "item" : "items"}
          <b>View bag</b>
          <ArrowRight size={16} />
        </button>
      )}
      {dialog === "item" && item && (
        <Modal title={item.name} onClose={() => setDialog(null)}>
          <img className="modal-food" src={item.image} alt={item.name} />
          <div className="line">
            <p>{item.description}</p>
            <b>{fmt(item.price)}</b>
          </div>
          {item.options.length > 0 && item.category_id !== dealCategory && (
            <fieldset>
              <legend>Customize</legend>
              {item.options.map((o) => (
                <label key={o.id} className="choice">
                  <input
                    type="checkbox"
                    disabled={!o.available}
                    checked={opts.includes(o.id)}
                    onChange={(e) =>
                      setOpts(
                        e.target.checked
                          ? [...opts, o.id]
                          : opts.filter((x) => x !== o.id),
                      )
                    }
                  />
                  {o.name}
                  <span>+{fmt(o.delta)}</span>
                </label>
              ))}
            </fieldset>
          )}
          <label className="field">
            Item notes <small>Optional</small>
            <textarea
              maxLength={300}
              placeholder="Any special instructions?"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </label>
          <div className="between">
            <Stepper
              count={qty}
              minus={() => setQty(Math.max(1, qty - 1))}
              plus={() => setQty(Math.min(99, qty + 1))}
            />
            <button
              className="primary"
              disabled={
                opts.length < item.min_options || opts.length > item.max_options
              }
              onClick={add}
            >
              Add to bag <Plus size={17} />
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
        </Modal>
      )}
      {dialog === "bag" && (
        <Modal
          title={revision ? "Preorder replacement" : "My bag"}
          onClose={() => setDialog(null)}
        >
          {!count && !pending ? (
            <div className="empty">
              <ShoppingBag size={40} />
              <h3>Your bag is empty</h3>
              <p>Choose something from the menu to get started.</p>
              <button className="primary" onClick={() => setDialog(null)}>
                Explore menu
              </button>
            </div>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                confirm();
              }}
            >
              <div className="bag-mode">
                {mode === "pickup" ? (
                  <ShoppingBag size={16} />
                ) : (
                  <Utensils size={16} />
                )}{" "}
                {label ||
                  (mode === "pickup" ? "Pickup order" : "Dine-in preorder")}
              </div>
              {cart.map((l, i) => {
                const it = menu?.items.find((x) => x.id === l.item_id);
                return (
                  <div className="bag-row" key={l.key}>
                    {it?.image && <img src={it.image} alt="" />}
                    <div>
                      <strong>{it?.name || "Unavailable item"}</strong>
                      <small>
                        {l.options
                          .map((x) => it?.options.find((o) => o.id === x)?.name)
                          .filter(Boolean)
                          .join(", ")}{" "}
                        {l.notes}
                      </small>
                      <Stepper
                        disabled={!!pending}
                        count={l.quantity}
                        minus={() => change(l.key, -1)}
                        plus={() => change(l.key, 1)}
                      />
                    </div>
                    <div>
                      {quote?.lines[i] &&
                        fmt(
                          quote.lines[i].unit_net_minor *
                            quote.lines[i].quantity,
                        )}
                      <button
                        type="button"
                        className="iconbtn"
                        disabled={!!pending}
                        onClick={() =>
                          setCart(cart.filter((x) => x.key !== l.key))
                        }
                        aria-label={"Remove " + it?.name}
                      >
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </div>
                );
              })}
              {quote && (
                <div className="totals">
                  <div className="between">
                    <span>Subtotal</span>
                    <span>{fmt(quote.subtotal_minor)}</span>
                  </div>
                  <div className="between">
                    <span>Tax</span>
                    <span>{fmt(quote.tax_minor)}</span>
                  </div>
                  <div className="between grand">
                    <b>Total</b>
                    <b>{fmt(quote.total_minor)}</b>
                  </div>
                </div>
              )}
              {!target && !loc && !pending && (
                <>
                  <label className="field">
                    Your name
                    <input
                      autoComplete="name"
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      maxLength={100}
                    />
                  </label>
                  <label className="field">
                    Contact number
                    <input
                      autoComplete="tel"
                      type="tel"
                      required
                      minLength={5}
                      maxLength={40}
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                    />
                  </label>
                  <p className="muted">
                    {mode === "pickup"
                      ? "Pay at the counter when you collect your order."
                      : "Show your arrival code to staff. Cooking starts when you are seated."}
                  </p>
                </>
              )}
              {pending && (
                <p role="status">
                  Checking submission. Retry to retrieve the original result.
                </p>
              )}
              {error && (
                <div className="alert" role="alert">
                  {error}{" "}
                  {!pending && (
                    <button
                      type="button"
                      onClick={() => refreshQuote((x) => x + 1)}
                    >
                      Refresh quote
                    </button>
                  )}
                </div>
              )}
              <button
                className="primary block"
                disabled={busy || (!pending && !quote)}
              >
                {busy
                  ? "Checking…"
                  : pending
                    ? "Retry original submission"
                    : revision
                      ? "Use this replacement"
                      : loc && !target
                        ? "Join table"
                        : target
                          ? "Send to kitchen"
                          : "Place order"}
                <ArrowRight size={16} />
              </button>
            </form>
          )}
        </Modal>
      )}
      {dialog === "join" && (
        <Modal title={"Join " + label} onClose={() => setDialog(null)}>
          <p>Enter the visit code your server supplied at seating.</p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              join();
            }}
          >
            <label className="field">
              Visit code
              <input
                required
                autoComplete="off"
                inputMode="numeric"
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />
            </label>
            {error && <p role="alert">{error}</p>}
            <button className="primary block" disabled={busy}>
              Join table <ArrowRight size={16} />
            </button>
          </form>
        </Modal>
      )}
      {dialog === "track" && (
        <Modal title="Track order" onClose={() => setDialog(null)}>
          {target && s?.role === "guest" && (
            <a className="order-link" href={"/track/" + target}>
              {label} · View shared bill <ChevronRight size={18} />
            </a>
          )}
          {history.map((o) => (
            <a className="order-link" href={"/track/" + o.id} key={o.id}>
              <ClipboardList size={20} />
              Order {o.number}
              <ChevronRight size={18} />
            </a>
          ))}
          {!history.length && !target && (
            <div className="empty">
              <PackageOpen size={42} />
              <h3>No orders on this device</h3>
              <p>
                Your private tracking link appears after you place an order.
              </p>
              <button className="primary" onClick={() => setDialog(null)}>
                Browse menu
              </button>
            </div>
          )}
        </Modal>
      )}
    </>
  );
}
function Stepper({
  count,
  minus,
  plus,
  disabled = false,
}: {
  count: number;
  minus: () => void;
  plus: () => void;
  disabled?: boolean;
}) {
  return (
    <div className="stepper">
      <button
        type="button"
        aria-label="Decrease quantity"
        disabled={disabled}
        onClick={minus}
      >
        <Minus size={15} />
      </button>
      <span>{count}</span>
      <button
        type="button"
        aria-label="Increase quantity"
        disabled={disabled}
        onClick={plus}
      >
        <Plus size={15} />
      </button>
    </div>
  );
}
