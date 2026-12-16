"use client";
import { useState, useEffect, useRef, useCallback } from "react";
import {
  LayoutDashboard,
  Utensils,
  ChefHat,
  Settings,
  BookOpen,
  LogOut,
  ChevronRight,
  RefreshCw,
} from "lucide-react";
import { Header, Modal } from "../../lib/ui";
import {
  api,
  session,
  send,
  errorText,
  money,
  minutes,
  localTime,
  ApiError,
  type Order,
  type Session,
} from "../../lib/client";
import Config from "./config";
import { TableQrButton, TableQrDialog, type TableLink } from "./table-qr";
import Detail, { type Action } from "./order";
type Summary = Omit<Order, "rounds" | "adjustments"> & {
  outstanding: number;
  oldest: string | null;
};
type Table = {
  id: string;
  label: string;
  qr?: TableLink;
  visit_id?: string;
  opened_at?: string;
  order_id?: string;
  bill?: Order["bill"];
};
type Ticket = {
  id: string;
  mode: string;
  table: string;
  order_no: number;
  round_no: number;
  queue_no: number;
  state: string;
  position?: number;
  released_at: string;
  lines: {
    name: string;
    quantity: number;
    notes: string;
    options: { name: string }[];
  }[];
  notices: { id: string; reason: string }[];
};
type Pending = { path: string; body: Record<string, unknown>; key: string };
const tabs = [
  ["Orders", LayoutDashboard],
  ["Tables", Utensils],
  ["Kitchen", ChefHat],
  ["Menu", BookOpen],
  ["Settings", Settings],
] as const;
export default function Staff() {
  const [s, setSession] = useState<Session | null>(null),
    [ready, setReady] = useState(false),
    [user, setUser] = useState(""),
    [pass, setPass] = useState(""),
    [err, setErr] = useState(""),
    [tab, setTab] = useState("Orders");
  const [orders, setOrders] = useState<Summary[]>([]),
    [tables, setTables] = useState<Table[]>([]),
    [tickets, setTickets] = useState<Ticket[]>([]),
    [oid, setOid] = useState(""),
    [detail, setDetail] = useState<Order | null>(null);
  const [filter, setFilter] = useState("open"),
    [mode, setMode] = useState(""),
    [table, setTable] = useState(""),
    [search, setSearch] = useState(""),
    [day, setDay] = useState(""),
    [offset, setOffset] = useState(0);
  const [last, setLast] = useState(""),
    [stale, setStale] = useState(false),
    [busy, setBusy] = useState(false),
    [code, setCode] = useState(""),
    [revision, bump] = useState(0),
    [zone, setZone] = useState("Asia/Karachi"),
    [pending, setPending] = useState<Pending | null>(null);
  const [qr, setQr] = useState<TableLink | null>(null);
  const writeLock = useRef(false);
  function adopt(a: Session) {
    setSession(a);
    setTab(a.role === "kitchen" ? "Kitchen" : "Orders");
    setPending(
      JSON.parse(
        sessionStorage.getItem("staff-pending:" + a.username) || "null",
      ),
    );
  }
  useEffect(() => {
    session(true)
      .then(adopt)
      .catch(() => {})
      .finally(() => setReady(true));
    setOid(new URLSearchParams(location.search).get("order") || "");
    api<{ settings: { timezone: string } }>("/menu")
      .then((m) => setZone(m.settings.timezone))
      .catch(() => {});
  }, []);
  const params = new URLSearchParams({
    status: filter,
    mode,
    table,
    search,
    offset: String(offset),
    limit: "40",
    ...(day ? { date: day } : {}),
  });
  const query = params.toString();
  useEffect(() => {
    if (!s) return;
    let live = true,
      inFlight = false,
      dirty = false;
    async function load() {
      if (inFlight) {
        dirty = true;
        return;
      }
      inFlight = true;
      try {
        const [os, ts, ks, od, links] = await Promise.all([
          tab === "Orders"
            ? api<Summary[]>("/staff/orders?" + query, {}, true)
            : Promise.resolve(null),
          (tab === "Tables" || oid) && s?.role !== "kitchen"
            ? api<Table[]>("/staff/tables", {}, true)
            : Promise.resolve(null),
          tab === "Kitchen"
            ? api<Ticket[]>("/kitchen/tickets", {}, true)
            : Promise.resolve(null),
          oid && s?.role !== "kitchen"
            ? api<Order>("/orders/" + oid, {}, true)
            : Promise.resolve(null),
          tab === "Tables" && s?.role === "manager"
            ? api<(TableLink & { id: string; active: boolean })[]>(
                "/admin/tables",
                {},
                true,
              )
            : Promise.resolve(null),
        ]);
        if (live) {
          if (os) setOrders(os);
          if (ts)
            setTables(
              ts.map((t) => ({
                ...t,
                qr: links?.find((l) => l.id === t.id && l.active),
              })),
            );
          if (ks) setTickets(ks);
          if (od)
            setDetail((old) =>
              old && old.id === od.id && old.version > od.version ? old : od,
            );
          setLast(new Date().toISOString());
          setStale(false);
        }
      } catch (e) {
        if (live) {
          setStale(true);
          if (e instanceof ApiError && e.status === 401) setSession(null);
        }
      } finally {
        inFlight = false;
        if (live && dirty) {
          dirty = false;
          load();
        }
      }
    }
    const stream = new EventSource("/api/staff/events");
    stream.onmessage = load;
    stream.addEventListener("connected", load);
    stream.onerror = () => {
      if (live) setStale(true);
    };
    load();
    const timer = setInterval(load, 8000);
    window.addEventListener("online", load);
    return () => {
      live = false;
      stream.close();
      clearInterval(timer);
      window.removeEventListener("online", load);
    };
  }, [s, tab, oid, query, revision]);
  const act: Action = async (path, body, onSuccess) => {
    if (!s || writeLock.current) return;
    writeLock.current = true;
    setBusy(true);
    setErr("");
    const storage = "staff-pending:" + s.username;
    const prior: Pending | null = JSON.parse(
      sessionStorage.getItem(storage) || "null",
    );
    try {
      if (
        prior &&
        (path !== prior.path ||
          JSON.stringify(body) !== JSON.stringify(prior.body))
      )
        throw new Error("Recover your pending action before starting another.");
      if (!prior) {
        if (detail && body.version !== undefined) {
          const fresh = await api<Order>("/orders/" + detail.id, {}, true);
          if (fresh.version !== body.version) {
            setDetail(fresh);
            throw new Error("The bill changed. Review the latest order.");
          }
        } else if (path.includes("/kitchen/"))
          await api("/kitchen/tickets", {}, true);
        else if (path.includes("/staff/")) await api("/staff/tables", {}, true);
      }
      const cmd = prior || { path, body, key: crypto.randomUUID() };
      sessionStorage.setItem(storage, JSON.stringify(cmd));
      setPending(cmd);
      const result = await send<Record<string, unknown>>(
        path,
        body,
        s,
        cmd.key,
      );
      sessionStorage.removeItem(storage);
      setPending(null);
      if (result.code) setCode(String(result.code));
      onSuccess?.(result);
      bump((v) => v + 1);
    } catch (e) {
      if (e instanceof ApiError && e.status < 500) {
        sessionStorage.removeItem(storage);
        setPending(null);
        bump((v) => v + 1);
      }
      setErr(errorText(e));
    } finally {
      writeLock.current = false;
      setBusy(false);
    }
  };
  async function login() {
    setBusy(true);
    setErr("");
    try {
      const guest = await session();
      const a = await send<Session>(
        "/staff/session",
        { username: user, password: pass },
        guest,
      );
      setPass("");
      adopt(a);
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  async function logout() {
    setQr(null);
    if (!s) return;
    try {
      await send("/staff/session", null, s, undefined, "DELETE");
      setSession(null);
      setDetail(null);
      setOid("");
      setErr("");
    } catch (e) {
      setErr(errorText(e));
    }
  }
  function open(id: string) {
    setErr("");
    setDetail(null);
    setOid(id);
  }
  function close() {
    setOid("");
    setDetail(null);
    window.history.replaceState(null, "", "/staff");
  }
  const notice = err && (
    <p role="alert" className="alert">
      {err}
    </p>
  );
  const retry = pending && (
    <div className="alert">
      An action is awaiting confirmation.{" "}
      <button disabled={busy} onClick={() => act(pending.path, pending.body)}>
        Retry original action
      </button>
    </div>
  );
  return (
    <>
      <Header staff />
      {!s ? (
        <main className="login">
          <section className="panel">
            <h2>Staff sign in</h2>
            {ready ? (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  login();
                }}
              >
                <label className="field">
                  Username
                  <input
                    autoComplete="username"
                    required
                    value={user}
                    onChange={(e) => setUser(e.target.value)}
                  />
                </label>
                <label className="field">
                  Password
                  <input
                    type="password"
                    autoComplete="current-password"
                    required
                    value={pass}
                    onChange={(e) => setPass(e.target.value)}
                  />
                </label>
                {notice}
                <button className="primary block" disabled={busy}>
                  Sign in
                </button>
              </form>
            ) : (
              <p>Checking session…</p>
            )}
          </section>
        </main>
      ) : (
        <main className="wrap workspace">
          <div className="staff-head">
            <div>
              <h1>Service workspace</h1>
              <p>
                {s.username} · {s.role === "foh" ? "Front of house" : s.role}
              </p>
            </div>
            <button className="tool" onClick={logout}>
              <LogOut size={16} />
              Sign out
            </button>
          </div>
          <nav className="tabs">
            {tabs
              .filter(
                ([t]) =>
                  s.role === "manager" ||
                  (s.role === "kitchen"
                    ? t === "Kitchen"
                    : t !== "Settings" &&
                      t !== "Menu" &&
                      (t !== "Kitchen" || s.role === "foh")),
              )
              .map(([t, Icon]) => (
                <button
                  key={t}
                  className={"tab " + (tab === t ? "on" : "")}
                  onClick={() => setTab(t)}
                >
                  <Icon size={16} />
                  {t}
                </button>
              ))}
          </nav>
          <div className="staff-subhead">
            <h2>{tab}</h2>
            <button className="tool small" onClick={() => bump((v) => v + 1)}>
              <RefreshCw size={14} />
              Refresh
            </button>
          </div>
          <p className="status" role="status">
            {stale ? "Connection stale · " : ""}
            {last
              ? "Last updated " + localTime(last, zone)
              : "Loading snapshot…"}
          </p>
          {!detail && notice}
          {!detail && retry}
          {tab === "Orders" && (
            <>
              <div className="chips">
                {[
                  ["waiting", "Waiting to be seated"],
                  ["open", "Active"],
                  ["ready", "Ready"],
                  ["closed", "Closed"],
                  ["", "All"],
                ].map(([k, v]) => (
                  <button
                    key={k}
                    className={"chip " + (filter === k ? "active" : "")}
                    onClick={() => {
                      setFilter(k);
                      setOffset(0);
                    }}
                  >
                    {v}
                  </button>
                ))}
              </div>
              <div className="toolbar mt-3">
                <input
                  className="control"
                  aria-label="Find order"
                  placeholder="Order number or name"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setOffset(0);
                  }}
                />
                <select
                  className="control"
                  aria-label="Service mode"
                  value={mode}
                  onChange={(e) => {
                    setMode(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">All modes</option>
                  <option value="pickup">Pickup</option>
                  <option value="dine_in">Dine-in</option>
                </select>
                <input
                  className="control"
                  aria-label="Table filter"
                  placeholder="Table label"
                  value={table}
                  onChange={(e) => {
                    setTable(e.target.value);
                    setOffset(0);
                  }}
                />
                <input
                  type="date"
                  className="control"
                  aria-label="Local service date"
                  value={day}
                  onChange={(e) => {
                    setDay(e.target.value);
                    setOffset(0);
                  }}
                />
              </div>
              <div className="work-list">
                {orders.map((o) => (
                  <button
                    key={o.id}
                    className="panel work-row"
                    onClick={() => open(o.id)}
                  >
                    <b>{o.order_number}</b>
                    <div className="order-data">
                      {o.table ? (
                        <strong className="order-table-label">
                          <Utensils size={15} />
                          {o.table}
                        </strong>
                      ) : (
                        <strong>{o.name || o.mode}</strong>
                      )}
                      <small>
                        {o.mode === "pickup" ? "Pickup" : "Dine-in"} ·{" "}
                        {localTime(o.created_at, zone)}
                      </small>
                    </div>
                    <div>
                      {o.summary}
                      <small>
                        {o.outstanding} outstanding ·{" "}
                        {o.oldest ? minutes(o.oldest) : "0 min"}
                      </small>
                    </div>
                    <div>
                      <b>
                        {money(
                          o.bill.total_minor,
                          o.bill.currency,
                          o.bill.scale,
                        )}
                      </b>
                      <small>{o.billing_state}</small>
                    </div>
                    <ChevronRight size={17} />
                  </button>
                ))}
                {!orders.length && (
                  <div className="empty panel">
                    <h3>No matching orders</h3>
                  </div>
                )}
              </div>
              <div className="actions mt-3">
                {offset > 0 && (
                  <button
                    className="tool"
                    onClick={() => setOffset(offset - 40)}
                  >
                    Previous
                  </button>
                )}
                {orders.length === 40 && (
                  <button
                    className="tool"
                    onClick={() => setOffset(offset + 40)}
                  >
                    Next
                  </button>
                )}
              </div>
            </>
          )}
          {tab === "Tables" && (
            <div className="tile-grid">
              {tables.map((t) => (
                <section className="panel" key={t.id}>
                  <h3>{t.label}</h3>
                  {t.qr && (
                    <TableQrButton
                      table={t.qr}
                      onClick={() => setQr(t.qr ?? null)}
                    />
                  )}
                  <span className="pill">
                    {t.visit_id ? "Occupied" : "Available"}
                  </span>
                  {t.visit_id ? (
                    <>
                      <p>Seated {localTime(t.opened_at!, zone)}</p>
                      <b>
                        {money(
                          t.bill!.total_minor,
                          t.bill!.currency,
                          t.bill!.scale,
                        )}
                      </b>
                      <button
                        className="tool"
                        onClick={() => open(t.order_id!)}
                      >
                        Open tab
                      </button>
                      {s.role !== "cashier" && (
                        <button
                          className="tool"
                          onClick={() =>
                            act(
                              "/staff/visits/" + t.visit_id + "/rotate-code",
                              {},
                            )
                          }
                        >
                          Issue fresh visit code
                        </button>
                      )}
                    </>
                  ) : (
                    s.role !== "cashier" && (
                      <button
                        disabled={busy}
                        className="primary"
                        onClick={() =>
                          act("/staff/tables/" + t.id + "/seat", {})
                        }
                      >
                        Seat walk-in
                      </button>
                    )
                  )}
                </section>
              ))}
            </div>
          )}
          {tab === "Kitchen" && (
            <div className="tile-grid">
              {tickets.map((t) => (
                <section className="panel ticket" key={t.id}>
                  <div className="between w-full">
                    <span className="pill">
                      {t.state} {t.position ? "· #" + t.position : ""}
                    </span>
                    <b>{minutes(t.released_at)}</b>
                  </div>
                  <h3>{t.table || "Pickup " + t.order_no}</h3>
                  <b>
                    Ticket {t.queue_no} ·{" "}
                    {t.round_no > 1 ? "New round " : "Round "}
                    {t.round_no}
                  </b>
                  {t.lines.map((l, i) => (
                    <div className="line" key={i}>
                      <div>
                        <strong>
                          {l.quantity} × {l.name}
                        </strong>
                        <small>{l.options.map((x) => x.name).join(", ")}</small>
                        <small>{l.notes}</small>
                      </div>
                    </div>
                  ))}
                  {t.notices.map((n) => (
                    <div className="alert" key={n.id}>
                      {n.reason}
                      {s.role !== "foh" && (
                        <button
                          onClick={() =>
                            act("/kitchen/tickets/" + t.id + "/acknowledge", {
                              notice_ids: [n.id],
                            })
                          }
                        >
                          Acknowledge
                        </button>
                      )}
                    </div>
                  ))}
                  {s.role !== "foh" &&
                    ["queued", "preparing"].includes(t.state) && (
                      <button
                        disabled={busy}
                        className="primary"
                        onClick={() =>
                          act("/kitchen/tickets/" + t.id + "/transition", {
                            state: t.state === "queued" ? "preparing" : "ready",
                          })
                        }
                      >
                        {t.state === "queued"
                          ? "Start preparing"
                          : "Mark ready"}
                      </button>
                    )}
                  {s.role !== "kitchen" &&
                    t.mode === "dine_in" &&
                    t.state === "ready" && (
                      <button
                        className="primary"
                        onClick={() =>
                          act("/kitchen/tickets/" + t.id + "/transition", {
                            state: "fulfilled",
                          })
                        }
                      >
                        Mark served
                      </button>
                    )}
                </section>
              ))}
              {!tickets.length && (
                <div className="empty panel">
                  <ChefHat size={32} />
                  <h3>Kitchen queue is clear</h3>
                </div>
              )}
            </div>
          )}
          {(tab === "Settings" || tab === "Menu") && (
            <Config key={tab} s={s} section={tab} refresh={revision} />
          )}
          {qr && <TableQrDialog table={qr} onClose={() => setQr(null)} />}
          {detail && oid && (
            <Modal wide title={detail.order_number} onClose={close}>
              {notice}
              {retry}
              <Detail
                key={detail.id}
                o={detail}
                s={s}
                act={act}
                tables={tables}
                zone={zone}
              />
            </Modal>
          )}
          {code && (
            <Modal title="Visit code" onClose={() => setCode("")}>
              <p>Give this code to the seated party.</p>
              <h2 className="my-4 tracking-widest">{code}</h2>
              <button className="primary" onClick={() => setCode("")}>
                Done
              </button>
            </Modal>
          )}
        </main>
      )}
    </>
  );
}
