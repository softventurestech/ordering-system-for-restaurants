"use client";
import { useEffect, useState } from "react";
import { Printer } from "lucide-react";
import {
  api,
  money,
  errorText,
  localTime,
  type Order,
} from "../../../lib/client";
import { BillView } from "../../../lib/ui";
type ReceiptData = {
  receipt_no: number;
  issued_at: string;
  snapshot: Order & {
    restaurant: string;
    timezone: string;
    payment: {
      tender: string;
      received: number;
      applied: number;
      change: number;
    };
  };
};
export default function Receipt({ id }: { id: string }) {
  const [r, set] = useState<ReceiptData | null>(null),
    [error, err] = useState(""),
    [staff, setStaff] = useState(false);
  useEffect(() => {
    const isStaff = new URLSearchParams(location.search).has("staff");
    setStaff(isStaff);
    api<ReceiptData>("/orders/" + id + "/receipt", {}, isStaff)
      .then(set)
      .catch((e) => err(errorText(e)));
  }, [id]);
  const o = r?.snapshot,
    fmt = (n: number) => money(n, o?.bill.currency, o?.bill.scale);
  return (
    <main className="receipt">
      <div className="no-print between">
        <a href={staff ? "/staff" : "/track/" + id}>← Back to order</a>
        <button disabled={!r} className="tool" onClick={() => window.print()}>
          <Printer size={16} />
          Print receipt
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      {r && o && (
        <section className="panel">
          <h1>{o.restaurant}</h1>
          <h2>Receipt #{r.receipt_no}</h2>
          <p>
            {localTime(r.issued_at, o.timezone)} · {o.order_number}
          </p>
          <p>{o.table || o.mode} · Paid</p>
          <BillView order={o} />
          <div className="line">
            <b>
              {o.payment.tender === "cash"
                ? "Cash received"
                : "Terminal payment"}
            </b>
            {fmt(o.payment.received)}
          </div>
          <div className="line">
            <b>Applied</b>
            {fmt(o.payment.applied)}
          </div>
          <div className="line">
            <b>Change</b>
            {fmt(o.payment.change)}
          </div>
        </section>
      )}
    </main>
  );
}
