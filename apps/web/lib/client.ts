import createClient from "openapi-fetch";
import type { components, paths } from "./schema";
export type Menu = components["schemas"]["Menu"];
export type Item = components["schemas"]["Item"];
export type Order = components["schemas"]["Order"];
export type Quote = components["schemas"]["Quoted"];
export type Accepted = components["schemas"]["Accepted"];
export type LineInput = components["schemas"]["CartLine"];
export type Session = {
  csrf: string;
  role: string;
  username: string;
  table_order: string | null;
};
export type CartEntry = {
  key: string;
  item_id: string;
  quantity: number;
  options: string[];
  notes: string;
};
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code: string,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  init: RequestInit = {},
  staff = false,
): Promise<T> {
  const res = await fetch("/api" + path, {
    ...init,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(staff ? { "x-interface": "staff" } : {}),
      ...init.headers,
    },
  });
  let data;
  try {
    data = await res.json();
  } catch {
    throw new Error("Connection interrupted. Check your connection and retry.");
  }
  if (!res.ok) {
    const d = data.detail;
    const message =
      d?.message ||
      (Array.isArray(d) ? d.map((x) => x.msg).join(". ") : "Request failed.");
    throw new ApiError(
      res.status,
      message + (d?.items ? " " + d.items.join(", ") : ""),
      d?.code || "invalid",
    );
  }
  return data as T;
}
export const session = (staff = false) => api<Session>("/session", {}, staff);
export async function quoteCart(
  cart: components["schemas"]["Quote"],
  s: Session,
): Promise<Quote> {
  const client = createClient<paths>({
    baseUrl: window.location.origin,
    cache: "no-store",
  });
  const result = await client.POST("/api/quotes", {
    body: cart,
    headers: {
      "x-csrf-token": s.csrf,
      ...(s.role === "guest" ? {} : { "x-interface": "staff" }),
    },
  });
  if (result.data) return result.data;
  const detail = (
    result.error as { detail?: { message?: string; code?: string } } | undefined
  )?.detail;
  throw new ApiError(
    result.response.status,
    detail?.message || "Review the selected items.",
    detail?.code || "quote_failed",
  );
}
export function send<T>(
  path: string,
  body: unknown,
  s: Session,
  key = crypto.randomUUID() as string,
  method = "POST",
) {
  return api<T>(
    path,
    {
      method,
      headers: { "x-csrf-token": s.csrf, "Idempotency-Key": key },
      ...(body == null ? {} : { body: JSON.stringify(body) }),
    },
    s.role !== "guest",
  );
}
export function money(minor: number, currency = "PKR", scale = 2) {
  return (
    currency +
    " " +
    (minor / 10 ** scale).toLocaleString("en-US", {
      minimumFractionDigits: 0,
      maximumFractionDigits: scale,
    })
  );
}
export const errorText = (e: unknown) =>
  e instanceof Error ? e.message : "Could not complete the request.";
export function stored<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem(key) || "null") ?? fallback;
  } catch {
    return fallback;
  }
}
export function minutes(iso: string) {
  return (
    Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000)) +
    " min"
  );
}
export function localTime(iso: string, timezone: string) {
  return new Date(iso).toLocaleString("en-GB", {
    timeZone: timezone,
    dateStyle: "short",
    timeStyle: "short",
  });
}
