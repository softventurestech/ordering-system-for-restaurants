import type { Metadata } from "next";
import "@fontsource/dm-sans/400.css";
import "@fontsource/dm-sans/500.css";
import "@fontsource/dm-sans/700.css";
import "@fontsource/barlow-condensed/700.css";
import "@fontsource/barlow-condensed/800.css";
import "./style.css";
import "./dining.css";
export const metadata: Metadata = {
  title: "Ember & Bun | Order online",
  description: "Order burger deals, sliders, grill plates, sides and house drinks for pickup or dine-in at Ember & Bun.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
