"use client";
import { useEffect, useState } from "react";
import { ArrowLeft, Plus, ReceiptText, RefreshCw } from "lucide-react";
import {
  api,
  session,
  errorText,
  ApiError,
  localTime,
  type Order,
} from "../../../lib/client";
import { Brand, BillView } from "../../../lib/ui";
export default function Track({ id }: { id: string }) {
  const [order, setOrder] = useState<Order | null>(null),
    [code, setCode] = useState(""),
    [err, setErr] = useState(""),
    [joined, setJoined] = useState(false),
    [last, setLast] = useState(""),
    [tz, setTz] = useState("Asia/Karachi"),
    [rev, setRev] = useState(0);
  useEffect(() => {
    let live = true,
      loading = false;
    const read = async () => {
      if (loading) return;
      loading = true;
      try {
        const o = await api<Order>("/orders/" + id);
        if (live) {
          setOrder((old) => (!old || old.version <= o.version ? o : old));
          setErr("");
          setLast(new Date().toISOString());
        }
      } catch (e) {
        if (live) {
          setErr(errorText(e));
          if (e instanceof ApiError && [401, 403, 404].includes(e.status)) {
            setOrder(null);
            setJoined(false);
            setCode("");
          }
        }
      } finally {
        loading = false;
      }
    };
    session()
      .then((s) => live && setJoined(s.table_order === id))
      .catch(() => {});
    api<{ settings: { timezone: string } }>("/menu")
      .then((m) => live && setTz(m.settings.timezone))
      .catch(() => {});
    setCode(
      JSON.parse(sessionStorage.getItem("orders") || "[]").find(
        (o: { id: string }) => o.id === id,
      )?.arrival || "",
    );
    read();
    const timer = setInterval(read, 5000);
    window.addEventListener("online", read);
    return () => {
      live = false;
      clearInterval(timer);
      window.removeEventListener("online", read);
    };
  }, [id, rev]);
  return (
    <>
      <header className="top">
        <div className="wrap head">
          <Brand />
          <a href="/" className="nav-button">
            <ArrowLeft size={16} /> Menu
          </a>
        </div>
      </header>
      <main className="tracking">
        <div className="between">
          <h1>{order?.order_number || "Order tracking"}</h1>
          <button className="tool" onClick={() => setRev((v) => v + 1)}>
            <RefreshCw size={15} /> Refresh
          </button>
        </div>
        {err && (
          <p className="alert" role="alert">
            Updates paused. {err}
          </p>
        )}
        {order && (
          <>
            <p>
              {order.table ||
                (order.mode === "pickup" ? "Pickup" : "Dine-in preorder")}{" "}
              · {order.stage} · {order.billing_state}
            </p>
            <section className="panel">
              <h2>
                {order.stage === "cancelled"
                  ? "Cancelled"
                  : order.stage === "cancel_pending"
                    ? "Cancellation pending"
                    : order.summary}
              </h2>
              {code && order.stage === "waiting" && (
                <p>
                  Show this arrival code to staff. Cooking starts when you are
                  seated. <b>{code}</b>
                </p>
              )}
              <p className="status">
                Last updated {last && localTime(last, tz)}
              </p>
              <div className="actions">
                <a className="tool" href="#bill">
                  View bill
                </a>
                {joined && order.stage === "open" && (
                  <a className="primary" href="/#menu">
                    <Plus size={16} />
                    Add more items
                  </a>
                )}
                {order.billing_state === "paid" && (
                  <a className="tool" href={"/receipt/" + id}>
                    <ReceiptText size={16} />
                    Receipt
                  </a>
                )}
              </div>
            </section>
            <section id="bill" className="panel">
              <h2>Running bill</h2>
              <BillView order={order} />
            </section>
          </>
        )}
      </main>
    </>
  );
}
