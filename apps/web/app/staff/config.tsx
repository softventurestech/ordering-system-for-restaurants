"use client";
import { useEffect, useRef, useState } from "react";
import MenuCard from "../../lib/menu-card";
import { dealCategory } from "../../lib/deals";
import { TableQrDialog, type TableLink } from "./table-qr";
import { QrCode, RefreshCw, Plus, Edit3, Search, Check } from "lucide-react";
import { api, send, errorText, money, type Session } from "../../lib/client";
import { Modal } from "../../lib/ui";
type Row = Record<string, string | boolean | number | Record<string, string[]>>;
const defs: Record<string, string[]> = {
  deals: [
    "name",
    "price",
    "description",
    "image",
    "available",
    "rate",
    "position",
    "archived",
  ],
  "menu-items": [
    "name",
    "category_id",
    "description",
    "image",
    "price",
    "rate",
    "min_options",
    "max_options",
    "position",
    "available",
    "archived",
  ],
  categories: ["name", "position", "archived"],
  "menu-options": ["name", "item_id", "delta", "available", "archived"],
  tables: ["label", "active"],
  settings: [
    "name",
    "currency",
    "scale",
    "timezone",
    "hours",
    "accepting",
    "charge_tax",
  ],
};
const numeric = [
  "price",
  "rate",
  "min_options",
  "max_options",
  "position",
  "delta",
  "scale",
  "charge_tax",
];
const bools = ["available", "active", "accepting", "archived"];
const labels: Record<string, string> = {
  name: "Name",
  description: "Description",
  label: "Table name",
  image: "Photo path",
  available: "Available to order",
  archived: "Archived",
  position: "Display order",
  active: "Active",
  currency: "Currency",
  timezone: "Time zone",
  accepting: "Accept orders",
  category_id: "Category",
  item_id: "Menu item",
  price: "Price",
  delta: "Extra price",
  rate: "Item tax (%)",
  charge_tax: "Charge tax (%)",
  scale: "Currency decimal places",
  hours: "Weekly hours (JSON, Monday = 0)",
  min_options: "Minimum options",
  max_options: "Maximum options",
};
const sections: Record<string, string> = {
  deals: "Deals",
  "menu-items": "Menu items",
  categories: "Categories",
  "menu-options": "Item options",
  tables: "Table setup",
  settings: "Restaurant",
};
const nouns: Record<string, string> = {
  deals: "deal",
  "menu-items": "menu item",
  categories: "category",
  "menu-options": "option",
  tables: "table",
  settings: "restaurant",
};
const advanced = ["rate", "min_options", "max_options", "position", "archived"];
export default function Config({
  s,
  section,
  refresh,
}: {
  s: Session;
  section: "Menu" | "Settings";
  refresh: number;
}) {
  const [resource, setResource] = useState(
    section === "Menu" ? "menu-items" : "settings",
  );
  return (
    <>
      <nav className="config-sections" aria-label={section + " sections"}>
        {(section === "Menu"
          ? ["menu-items", "deals", "categories", "menu-options"]
          : ["settings", "tables"]
        ).map((k) => (
          <button
            key={k}
            aria-pressed={resource === k}
            onClick={() => setResource(k)}
          >
            {sections[k]}
          </button>
        ))}
      </nav>
      <ResourceEditor
        key={resource}
        resource={resource}
        s={s}
        refresh={refresh}
      />
    </>
  );
}
function ResourceEditor({
  resource: key,
  s,
  refresh,
}: {
  resource: string;
  s: Session;
  refresh: number;
}) {
  const [category, setCategory] = useState(""),
    [query, setQuery] = useState(""),
    [loaded, setLoaded] = useState(false);
  const isDeal = key === "deals";
  const submission = useRef<{ body: string; key: string } | null>(null);
  const illustrated = isDeal || key === "menu-items";
  const [policy, setPolicy] = useState<{
    currency: string;
    scale: number;
  } | null>(null);
  const [rows, setRows] = useState<Row[]>([]),
    [refs, setRefs] = useState<Row[]>([]),
    [editing, setEditing] = useState<Row | null>(null),
    [id, setId] = useState(""),
    [error, setError] = useState(""),
    [rev, setRev] = useState(0),
    [qr, setQr] = useState<TableLink | null>(null),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true;
    Promise.all([
      api<Row[]>("/admin/" + (isDeal ? "menu-items" : key), {}, true),
      key === "menu-options" || illustrated
        ? api<Row[]>(
            "/admin/" + (key === "menu-options" ? "menu-items" : "categories"),
            {},
            true,
          )
        : Promise.resolve([]),
      api<Row[]>("/admin/settings", {}, true),
    ])
      .then(([a, b, settings]) => {
        if (live) {
          setRows(
            a.sort(
              (x, y) =>
                Number(x.position ?? 0) - Number(y.position ?? 0) ||
                String(x.name ?? x.label).localeCompare(
                  String(y.name ?? y.label),
                ),
            ),
          );
          setPolicy({
            currency: String(settings[0].currency),
            scale: Number(settings[0].scale),
          });
          setLoaded(true);
          setRefs(
            b.filter((r) =>
              key === "menu-options"
                ? r.category_id !== dealCategory
                : isDeal || r.id !== dealCategory,
            ),
          );
          setError("");
        }
      })
      .catch((e) => live && setError(errorText(e)));
    return () => {
      live = false;
    };
  }, [key, rev, refresh, isDeal, illustrated]);
  function edit(r?: Row) {
    submission.current = null;
    const data: Row = {};
    for (const f of defs[key]) {
      const v =
        r?.[f] ??
        (bools.includes(f)
          ? f !== "archived"
          : numeric.includes(f)
            ? f === "max_options"
              ? 3
              : 0
            : f.endsWith("_id")
              ? String(refs[0]?.id || "")
              : "");
      data[f] = ["price", "delta"].includes(f)
        ? (Number(v) / 10 ** policy!.scale).toFixed(policy!.scale)
        : ["rate", "charge_tax"].includes(f)
          ? Number(v) / 100
          : typeof v === "object"
            ? JSON.stringify(v)
            : v;
    }
    if (isDeal && !r) data.image = "/food/smash-meal.webp";
    setId(r ? String(r.id) : "");
    setEditing(data);
    setError("");
  }
  async function save() {
    if (!editing) return;
    setBusy(true);
    try {
      const body = { ...editing };
      if (key === "settings") body.hours = JSON.parse(String(body.hours));
      for (const f of numeric) if (f in body) body[f] = Number(body[f]);
      for (const f of ["price", "delta"])
        if (f in body)
          body[f] = Math.round(Number(body[f]) * 10 ** policy!.scale);
      for (const f of ["rate", "charge_tax"])
        if (f in body) body[f] = Math.round(Number(body[f]) * 100);
      if (!body.image) delete body.image;
      const serialized = JSON.stringify(body);
      if (submission.current?.body !== serialized)
        submission.current = { body: serialized, key: crypto.randomUUID() };
      await send(
        "/admin/" + key + (id ? "/" + id : ""),
        body,
        s,
        submission.current.key,
        id ? "PATCH" : "POST",
      );
      setEditing(null);
      setRev((n) => n + 1);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  function showQr(r: Row) {
    setQr({
      label: String(r.label),
      locator: String(r.locator),
      menu_url: r.menu_url ? String(r.menu_url) : undefined,
    });
  }
  const photos = [
    ...new Set(rows.map((r) => String(r.image || "")).filter(Boolean)),
  ];
  const categoryName = (r: Row) =>
    String(refs.find((c) => c.id === r.category_id)?.name || "");
  const visible = rows.filter(
    (r) =>
      (!illustrated || (r.category_id === dealCategory) === isDeal) &&
      (key !== "menu-options" || refs.some((item) => item.id === r.item_id)) &&
      (!category || r.category_id === category) &&
      String(r.name).toLowerCase().includes(query.trim().toLowerCase()),
  );
  function field(f: string) {
    if (!editing || !policy) return null;
    const value = editing[f],
      update = (v: string | boolean) => setEditing({ ...editing, [f]: v });
    if (f === "image")
      return (
        <fieldset className="photo-choice" key={f}>
          <legend>Menu photo</legend>
          {photos.length > 0 && (
            <div className="photo-options">
              {photos.map((photo) => (
                <button
                  key={photo}
                  type="button"
                  aria-label={"Use photo " + photo.split("/").pop()}
                  aria-pressed={value === photo}
                  onClick={() => update(photo)}
                >
                  <img src={photo} alt="" />
                  {value === photo && <Check size={17} />}
                </button>
              ))}
            </div>
          )}
          <label className="field">
            Photo path
            <input
              placeholder="/food/classic.jpg"
              value={String(value)}
              onChange={(e) => update(e.target.value)}
            />
          </label>
        </fieldset>
      );
    const isPrice = ["price", "delta"].includes(f),
      isRate = ["rate", "charge_tax"].includes(f);
    return (
      <label key={f} className={bools.includes(f) ? "choice" : "field"}>
        {isDeal && f === "description" ? "What's included" : labels[f] || f}
        {isPrice ? " (" + policy.currency + ")" : ""}
        {bools.includes(f) ? (
          <input
            type="checkbox"
            checked={Boolean(value)}
            onChange={(e) => update(e.target.checked)}
          />
        ) : f.endsWith("_id") ? (
          <select
            required
            value={String(value)}
            onChange={(e) => update(e.target.value)}
          >
            {refs.map((x) => (
              <option key={String(x.id)} value={String(x.id)}>
                {String(x.name)}
              </option>
            ))}
          </select>
        ) : f === "description" ? (
          <textarea
            required={isDeal}
            value={String(value)}
            onChange={(e) => update(e.target.value)}
            maxLength={600}
          />
        ) : (
          <input
            required
            type={numeric.includes(f) ? "number" : "text"}
            min={isPrice || isRate ? 0 : undefined}
            max={isRate ? 100 : undefined}
            step={isPrice ? 10 ** -policy.scale : isRate ? 0.01 : undefined}
            value={String(value)}
            onChange={(e) => update(e.target.value)}
          />
        )}
      </label>
    );
  }
  return (
    <>
      <div className="catalog-toolbar">
        {illustrated && (
          <>
            <label className="search">
              <Search size={16} />
              <input
                aria-label="Search menu items"
                placeholder="Search menu items…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            {!isDeal && (
              <select
                className="control"
                aria-label="Menu category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                <option value="">All categories</option>
                {refs.map((c) => (
                  <option key={String(c.id)} value={String(c.id)}>
                    {String(c.name)}
                  </option>
                ))}
              </select>
            )}
          </>
        )}
        {key !== "settings" && (
          <button disabled={!loaded} className="primary" onClick={() => edit()}>
            <Plus size={16} />
            Add {nouns[key]}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
      {!loaded && !error && (
        <p className="status">Loading {sections[key].toLowerCase()}…</p>
      )}
      {illustrated ? (
        <>
          <div className="food-grid catalog-grid">
            {visible.map((r, index) => (
              <MenuCard
                key={String(r.id)}
                name={String(r.name)}
                image={String(r.image || "")}
                description={String(r.description || "")}
                category={categoryName(r)}
                price={money(Number(r.price), policy!.currency, policy!.scale)}
                eager={index < 3}
                status={
                  r.archived ||
                  refs.find((c) => c.id === r.category_id)?.archived
                    ? "Archived"
                    : r.available
                      ? ""
                      : "Sold out"
                }
                photoLabel={"Edit photo and details for " + r.name}
                onSelect={() => edit(r)}
                action={
                  <button
                    className="add"
                    onClick={() => edit(r)}
                    aria-label={"Edit " + r.name}
                  >
                    <Edit3 size={15} />
                    Edit
                  </button>
                }
              />
            ))}
          </div>
          {loaded && !visible.length && (
            <p className="empty">No matching menu items.</p>
          )}
        </>
      ) : (
        <div className="work-list">
          {visible.map((r) => (
            <div className="work-row panel" key={String(r.id)}>
              <strong>{String(r.name || r.label)}</strong>
              <div className="actions">
                {key === "tables" && (
                  <>
                    <button
                      disabled={!r.active}
                      className="tool"
                      onClick={() => showQr(r)}
                    >
                      <QrCode size={15} />
                      Print QR
                    </button>
                    <button
                      className="tool"
                      onClick={async () => {
                        if (
                          !confirm(
                            "Rotate this link and invalidate the old printed QR?",
                          )
                        )
                          return;
                        try {
                          const t = await send<Row>(
                            "/admin/tables/" + r.id + "/rotate-qr",
                            {},
                            s,
                          );
                          showQr(t);
                          setRev((v) => v + 1);
                        } catch (e) {
                          setError(errorText(e));
                        }
                      }}
                    >
                      <RefreshCw size={15} />
                      Rotate link
                    </button>
                  </>
                )}
                <button className="tool" onClick={() => edit(r)}>
                  <Edit3 size={15} />
                  Edit
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      {editing && (
        <Modal
          title={(id ? "Edit " : "Add ") + nouns[key]}
          onClose={() => setEditing(null)}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              save();
            }}
          >
            {key === "menu-items" ? (
              <>
                {[
                  "name",
                  "category_id",
                  "price",
                  "description",
                  "image",
                  "available",
                ].map(field)}
                <details className="advanced-fields">
                  <summary>Tax, options &amp; display settings</summary>
                  {advanced.map(field)}
                </details>
              </>
            ) : (
              defs[key].map(field)
            )}
            {error && <p role="alert">{error}</p>}
            <button className="primary block" disabled={busy}>
              Save changes
            </button>
          </form>
        </Modal>
      )}
      {qr && <TableQrDialog table={qr} onClose={() => setQr(null)} />}
    </>
  );
}
