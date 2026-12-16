"use client";
import { useState } from "react";
import { Plus, Printer } from "lucide-react";
import { BillView } from "../../lib/ui";
import { type Order, type Session, money, localTime } from "../../lib/client";
export type Action = (
  path: string,
  body: Record<string, unknown>,
  onSuccess?: (result: Record<string, unknown>) => void,
) => Promise<void>;
export default function Detail({
  o,
  s,
  act,
  tables,
  zone,
}: {
  o: Order;
  s: Session;
  act: Action;
  tables: { id: string; label: string; visit_id?: string }[];
  zone: string;
}) {
  const [form, setForm] = useState(""),
    [kind, setKind] = useState("void"),
    [line, setLine] = useState(""),
    [reason, setReason] = useState(""),
    [amount, setAmount] = useState(""),
    [qty, setQty] = useState(1),
    [tender, setTender] = useState("cash"),
    [table, setTable] = useState(""),
    [code, setCode] = useState(""),
    [agreed, setAgreed] = useState(false),
    [version, setVersion] = useState(o.version);
  const mgr = s.role === "manager",
    foh = mgr || s.role === "foh",
    cash = mgr || s.role === "cashier",
    lines = o.rounds.flatMap((r) => r.lines),
    p = "/orders/" + o.id;
  const fmt = (n: number) => money(n, o.bill.currency, o.bill.scale),
    minor = (v: string) => Math.round(Number(v) * 10 ** o.bill.scale);
  const free = tables.filter((t) => !t.visit_id);
  function start(f: string) {
    setForm(f);
    setVersion(o.version);
    setReason("");
    setAmount(
      f === "settle"
        ? (o.bill.total_minor / 10 ** o.bill.scale).toString()
        : "",
    );
    setLine(lines.find((l) => l.remaining)?.id || "");
    setTable(free[0]?.id || "");
  }
  function submit() {
    const ok = () => setForm("");
    if (form === "settle")
      return act(
        p + "/settle",
        { version, total: o.bill.total_minor, tender, received: minor(amount) },
        () => location.assign("/receipt/" + o.id + "?staff=1"),
      );
    if (form === "cancel") return act(p + "/cancel", { version, reason }, ok);
    if (form === "adjust")
      return act(
        p + "/adjustments",
        {
          version,
          kind,
          reason,
          line_id: kind === "charge" ? null : line,
          quantity: kind === "void" ? qty : 0,
          amount: ["comp", "void"].includes(kind) ? 0 : minor(amount),
        },
        ok,
      );
    if (form === "seat")
      return act(
        "/staff/tables/" + table + "/seat",
        { order_id: o.id, version, arrival_code: code },
        ok,
      );
    if (form === "revise")
      return act(
        p + "/revise-preorder",
        {
          version,
          reason,
          line_ids: [line],
          quote: sessionStorage.getItem("revision:" + o.id) || null,
          guest_agreed: agreed,
        },
        () => {
          sessionStorage.removeItem("revision:" + o.id);
          ok();
        },
      );
  }
  return (
    <>
      <p className="role-notice">
        {o.table || o.name || o.mode} · {o.stage} · {o.summary} ·{" "}
        {o.billing_state}
      </p>
      {o.contact && <p>{o.contact}</p>}
      <BillView order={o} />
      <div className="actions">
        {o.stage === "open" && (
          <>
            <a className="tool" href={"/?staff=1&order=" + o.id + "#menu"}>
              <Plus size={15} />
              Add items
            </a>
            {foh && (
              <button className="tool" onClick={() => start("adjust")}>
                Adjust bill
              </button>
            )}
            {cash && (
              <button className="primary" onClick={() => start("settle")}>
                {o.mode === "pickup" ? "Collect and settle" : "Settle bill"}
              </button>
            )}
          </>
        )}
        {foh && o.stage === "waiting" && (
          <>
            <button className="tool" onClick={() => start("seat")}>
              Seat preorder
            </button>
            <button className="tool" onClick={() => start("revise")}>
              Revise preorder
            </button>
          </>
        )}
        {foh && ["waiting", "open"].includes(o.stage) && (
          <button className="tool" onClick={() => start("cancel")}>
            {!o.rounds.length ? "Release empty visit" : "Cancel order"}
          </button>
        )}
        {cash && o.billing_state === "paid" && (
          <a className="tool" href={"/receipt/" + o.id + "?staff=1"}>
            <Printer size={16} />
            Reprint receipt
          </a>
        )}
        {foh &&
          o.mode === "dine_in" &&
          o.rounds
            .filter((r) => r.state === "ready")
            .map((r) => (
              <button
                className="tool"
                key={r.id}
                onClick={() =>
                  act("/kitchen/tickets/" + r.ticket_id + "/transition", {
                    state: "fulfilled",
                  })
                }
              >
                Serve round {r.round_no}
              </button>
            ))}
      </div>
      {form && (
        <form
          className="panel mt-3"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          {form === "settle" && (
            <>
              <h3>Review tender</h3>
              <p>Amount due {fmt(o.bill.total_minor)}</p>
              <label className="field">
                Tender
                <select
                  value={tender}
                  onChange={(e) => setTender(e.target.value)}
                >
                  <option value="cash">Cash</option>
                  <option value="terminal">Paid by terminal</option>
                </select>
              </label>
            </>
          )}
          {form === "adjust" && (
            <label className="field">
              Adjustment
              <select value={kind} onChange={(e) => setKind(e.target.value)}>
                {(mgr
                  ? ["void", "charge", "discount", "comp", "offset"]
                  : ["void"]
                ).map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </label>
          )}
          {(form === "revise" || (form === "adjust" && kind !== "charge")) && (
            <label className="field">
              Order line
              <select
                value={line}
                onChange={(e) => setLine(e.target.value)}
                required
              >
                {lines.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name} · {l.remaining} remaining
                  </option>
                ))}
              </select>
            </label>
          )}
          {(form === "settle" ||
            (form === "adjust" &&
              ["discount", "charge", "offset"].includes(kind))) && (
            <label className="field">
              {form === "settle" ? "Amount received" : "Amount"} (
              {o.bill.currency})
              <input
                required
                type="number"
                min="0"
                step={1 / 10 ** o.bill.scale}
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
            </label>
          )}
          {form === "adjust" && kind === "void" && (
            <label className="field">
              Quantity to void
              <input
                required
                type="number"
                min={1}
                value={qty}
                onChange={(e) => setQty(Number(e.target.value))}
              />
            </label>
          )}
          {["adjust", "cancel", "revise"].includes(form) && (
            <label className="field">
              Reason
              <input
                required
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            </label>
          )}
          {form === "seat" && (
            <>
              <label className="field">
                Available table
                <select
                  required
                  value={table}
                  onChange={(e) => setTable(e.target.value)}
                >
                  {free.map((t) => (
                    <option value={t.id} key={t.id}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Arrival code
                <input
                  required
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                />
              </label>
            </>
          )}
          {form === "revise" && (
            <>
              <a
                className="linkbtn"
                href={"/?staff=1&order=" + o.id + "&revise=1#menu"}
              >
                Choose replacement items
              </a>
              {sessionStorage.getItem("revision:" + o.id) && (
                <p>Replacement quote attached.</p>
              )}
              <label className="choice">
                <input
                  type="checkbox"
                  required
                  checked={agreed}
                  onChange={(e) => setAgreed(e.target.checked)}
                />
                Guest agreed to this revision
              </label>
            </>
          )}
          {version !== o.version && (
            <p className="alert">
              Order changed. Reopen this action to review the latest bill.
            </p>
          )}
          <div className="actions">
            <button className="primary" disabled={version !== o.version}>
              Confirm{" "}
              {form === "adjust"
                ? "adjustment"
                : form === "settle"
                  ? "settlement"
                  : form}
            </button>
            <button type="button" className="tool" onClick={() => setForm("")}>
              Back
            </button>
          </div>
        </form>
      )}
      <details className="mt-4">
        <summary>Order timeline</summary>
        {o.events?.map((e, i) => (
          <p key={i}>
            {localTime(String(e.created_at), zone)} ·{" "}
            {String(e.event_type).replaceAll("_", " ")}
            {e.actor ? " · staff " + String(e.actor).slice(0, 8) : ""}
          </p>
        ))}
      </details>
    </>
  );
}
