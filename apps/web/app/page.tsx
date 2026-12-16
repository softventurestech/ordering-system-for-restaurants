import Storefront from "./storefront";
import type { Menu } from "../lib/client";
export const dynamic = "force-dynamic";
export default async function Page() {
  let menu: Menu | null = null;
  try {
    const res = await fetch(
      (process.env.API_ORIGIN || "http://127.0.0.1:8000") + "/api/menu",
      { cache: "no-store", signal: AbortSignal.timeout(5000) },
    );
    if (res.ok) menu = await res.json();
  } catch {}
  return <Storefront initial={menu} />;
}
