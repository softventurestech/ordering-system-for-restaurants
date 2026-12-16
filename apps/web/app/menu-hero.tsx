"use client";
import { useState } from "react";
import { ArrowDownRight, ChevronLeft, ChevronRight } from "lucide-react";
import { dealCategory } from "../lib/deals";
import type { Menu } from "../lib/client";

export default function MenuHero({
  menu,
  browse,
}: {
  menu: Menu | null;
  browse: (category: string) => void;
}) {
  const [index, setIndex] = useState(0);
  const slides = [
    {
      title: "The smash",
      accent: "collection.",
      detail: "Seared beef, melted cheddar and house pickles.",
      image: "smash-campaign",
      category: menu?.categories.find((c) => c.name === "Burgers")?.id,
      action: "Explore burgers",
    },
    {
      title: "Made for",
      accent: "sharing.",
      detail: "Burger trays and slider boxes with the sides included.",
      image: "house-feast",
      category: dealCategory,
      action: "See best deals",
    },
    {
      title: "Something",
      accent: "chilled.",
      detail: "Fresh lime, fruit coolers and slow-brewed iced tea.",
      image: "mint-lime",
      category: menu?.categories.find((c) => c.name === "Drinks")?.id,
      action: "Explore drinks",
    },
  ].filter(
    (slide, i) =>
      i === 0 ||
      menu?.items.some((item) => item.category_id === slide.category),
  );
  const current = index % slides.length,
    slide = slides[current];
  return (
    <section
      className={"campaign campaign-" + slide.image}
      aria-label="Menu highlights"
      aria-roledescription="carousel"
    >
      <img
        className="campaign-photo"
        src={"/food/" + slide.image + ".webp"}
        alt=""
        fetchPriority="high"
      />
      <div className="campaign-copy" aria-live="polite">
        {menu && (
          <span className="campaign-status">
            <i className={menu.open ? "dot open" : "dot"} />
            Kitchen {menu.open ? "open" : "closed"}
          </span>
        )}
        <h1>
          {slide.title}
          <br />
          <em>{slide.accent}</em>
        </h1>
        <p>{slide.detail}</p>
        <a href="#menu" onClick={() => browse(slide.category || "All items")}>
          {slide.action}
          <ArrowDownRight size={17} />
        </a>
      </div>
      {slides.length > 1 && (
        <div className="campaign-controls">
          <button
            aria-label="Previous menu highlight"
            onClick={() =>
              setIndex((current + slides.length - 1) % slides.length)
            }
          >
            <ChevronLeft size={18} />
          </button>
          <span>
            {String(current + 1).padStart(2, "0")} /{" "}
            {String(slides.length).padStart(2, "0")}
          </span>
          <button
            aria-label="Next menu highlight"
            onClick={() => setIndex((current + 1) % slides.length)}
          >
            <ChevronRight size={18} />
          </button>
        </div>
      )}
    </section>
  );
}
