"use client";
import { useEffect, useRef } from "react";
import {
  Flame,
  X,
  ClipboardList,
  ShoppingBag,
  ArrowUpRight,
} from "lucide-react";
import type { Order } from "./client";
import { money } from "./client";
export function Brand() {
  return (
    <a className="brand" href="/" aria-label="Ember and Bun home">
      <span className="brand-icon">
        <Flame size={27} strokeWidth={2.5} />
      </span>
      <span>
        EMBER <i>&</i> BUN
      </span>
    </a>
  );
}
export function Header({
  count = 0,
  onBag,
  onTrack,
  staff = false,
}: {
  count?: number;
  onBag?: () => void;
  onTrack?: () => void;
  staff?: boolean;
}) {
  return (
    <header className={staff ? "top" : "top dining-header"}>
      <div className="wrap head">
        <Brand />
        {staff ? (
          <a className="nav-button" href="/">
            Guest menu <ArrowUpRight size={16} />
          </a>
        ) : (
          <nav>
            <a className="menu-link" href="#menu">
              Menu
            </a>
            <button
              aria-label="Track order"
              className="track-link"
              onClick={onTrack}
            >
              <ClipboardList size={17} /> <span>Track order</span>
            </button>
            <button
              aria-label={"My bag, " + count + " items"}
              className="bag-button"
              onClick={onBag}
            >
              <ShoppingBag size={17} /> <span>My bag</span>
              <b>{count}</b>
            </button>
          </nav>
        )}
      </div>
    </header>
  );
}
export function Footer({
  categories,
  featured,
  browse,
  onTrack,
}: {
  categories: { id: string; name: string }[];
  featured?: { name: string; image: string; category_id: string };
  browse: (id: string) => void;
  onTrack: () => void;
}) {
  return (
    <footer className="dining-footer">
      <div className="wrap">
        <div className="footer-columns">
          <div className="footer-identity">
            <Brand />
            <p>From the grill, for pickup or your table.</p>
          </div>
          <nav aria-label="Browse the menu">
            <h2>On the menu</h2>
            {categories.map((c) => (
              <a href="#menu" key={c.id} onClick={() => browse(c.id)}>
                {c.name}
              </a>
            ))}
          </nav>
          <div>
            <h2>Ordering</h2>
            <button onClick={onTrack}>
              Find my order <ArrowUpRight size={14} />
            </button>
            <p>
              Dining in? Scan the QR on your table and enter the visit code from
              your server.
            </p>
            <a href="/staff">
              Staff sign in <ArrowUpRight size={14} />
            </a>
          </div>
          {featured && (
            <a
              className="footer-special"
              href="#menu"
              onClick={() => browse(featured.category_id)}
            >
              <img src={featured.image} loading="lazy" alt="" />
              <span>
                <small>Best deals</small>
                <strong>{featured.name}</strong>
              </span>
              <ArrowUpRight size={16} />
            </a>
          )}
        </div>
        <div className="footer-base">
          <span>© {new Date().getFullYear()} Ember &amp; Bun</span>
          <a href="#menu" onClick={() => browse("All items")}>
            Back to menu ↑
          </a>
        </div>
      </div>
    </footer>
  );
}
export function Modal({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    const prev = document.activeElement as HTMLElement;
    el.showModal();
    return () => {
      el.close();
      prev?.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "modal wide" : "modal"}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
      aria-label={title}
    >
      <div className="modal-inner">
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="iconbtn" onClick={onClose} aria-label="Close">
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function BillView({ order }: { order: Order }) {
  const b = order.bill,
    fmt = (n: number) => money(n, b.currency, b.scale);
  return (
    <>
      <div className="round-list">
        {order.rounds.map((r) => (
          <section className="round" key={r.id}>
            <div className="between">
              <strong>
                Round {r.round_no} <small>· {r.source}</small>
              </strong>
              <span className="pill">
                {r.state === "fulfilled"
                  ? order.mode === "pickup"
                    ? "Collected"
                    : "Served"
                  : r.state || "Waiting for seating"}
              </span>
            </div>
            {r.lines.map((l) => (
              <div key={l.id} className="line">
                <div>
                  <b>
                    {l.remaining} × {l.name}
                  </b>{" "}
                  <small>{fmt(l.unit_net_minor)} each</small>
                  {l.options.map((o) => (
                    <small key={o.id}>{o.name}</small>
                  ))}
                  {l.notes && <small>{l.notes}</small>}
                  {l.remaining !== l.quantity && (
                    <small>{l.quantity - l.remaining} voided</small>
                  )}
                </div>
                <span>{fmt(l.basis)}</span>
              </div>
            ))}
          </section>
        ))}
      </div>
      {order.adjustments.map((d) => (
        <div key={d.id} className="line">
          <div>
            <strong className="capitalize">{d.kind}</strong>
            {d.reason && <small>{d.reason}</small>}
          </div>
          <span>
            {d.kind === "void" ? d.quantity + " portion(s)" : fmt(d.amount)}
          </span>
        </div>
      ))}
      <div className="totals">
        {[
          ["Food subtotal", b.subtotal_minor],
          ["Charges", b.charge_minor],
          ["Discounts", -b.discount_minor],
          ["Tax", b.tax_minor],
        ].map(([k, v]) => (
          <div className="between" key={k}>
            <span>{k}</span>
            <span>{fmt(Number(v))}</span>
          </div>
        ))}
        <div className="between grand">
          <b>Total</b>
          <b>{fmt(b.total_minor)}</b>
        </div>
      </div>
    </>
  );
}
