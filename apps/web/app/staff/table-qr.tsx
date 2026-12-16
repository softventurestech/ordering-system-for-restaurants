"use client";
import { useEffect, useState } from "react";
import QRCode from "qrcode";
import { ArrowUpRight, Printer, QrCode } from "lucide-react";
import { Modal } from "../../lib/ui";

export type TableLink = { label: string; locator: string; menu_url?: string };
function useTableQr(table: TableLink) {
  const [image, setImage] = useState("");
  const [error, setError] = useState(false);
  const url = new URL("/", window.location.origin);
  url.searchParams.set("table", table.locator);
  const link = table.menu_url || url.href;
  useEffect(() => {
    let current = true;
    setImage("");
    setError(false);
    QRCode.toDataURL(link, { width: 420, margin: 4, errorCorrectionLevel: "M" })
      .then((src) => {
        if (current) setImage(src);
      })
      .catch(() => {
        if (current) setError(true);
      });
    return () => {
      current = false;
    };
  }, [link]);
  return { link, image, error };
}
export function TableQrButton({
  table,
  onClick,
}: {
  table: TableLink;
  onClick: () => void;
}) {
  const { image } = useTableQr(table);
  return (
    <button
      className="table-qr-button"
      onClick={onClick}
      aria-label={"View QR code for " + table.label}
    >
      {image ? <img src={image} alt="" /> : <QrCode size={38} />}
      <span>
        <b>Table QR code</b>
        <small>View &amp; print</small>
      </span>
      <ArrowUpRight size={15} />
    </button>
  );
}
export function TableQrDialog({
  table,
  onClose,
}: {
  table: TableLink;
  onClose: () => void;
}) {
  const { image, link, error } = useTableQr(table);
  const loopback = ["localhost", "127.0.0.1", "[::1]"].includes(
    new URL(link).hostname,
  );
  return (
    <Modal title={"QR code · " + table.label} onClose={onClose}>
      <section id="print-table" className="table-sign">
        <h2>{table.label}</h2>
        {image ? (
          <img
            className="qr"
            src={image}
            alt={"Ordering QR for " + table.label}
          />
        ) : (
          <p role="status">
            {error
              ? "QR code could not be generated. Reopen this window to retry."
              : "Generating QR code…"}
          </p>
        )}
        <p>
          <strong>Scan to order</strong>
          <br />
          Enter the visit code from your server to add food to this table.
        </p>
      </section>
      {loopback && (
        <p className="qr-local-note no-print">
          This code opens localhost. Set PUBLIC_BASE_URL to the restaurant’s
          guest-facing HTTPS address before printing signs for the dining room.
        </p>
      )}
      <div className="actions qr-actions no-print">
        <a className="tool" href={link} target="_blank" rel="noreferrer">
          Open guest menu <ArrowUpRight size={15} />
        </a>
        <button
          disabled={!image}
          className="primary"
          onClick={() => window.print()}
        >
          <Printer size={15} />
          Print QR code
        </button>
      </div>
    </Modal>
  );
}
