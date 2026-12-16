import { Flame } from "lucide-react";
import type { ReactNode } from "react";

type Props = {
  name: string;
  image: string;
  description: string;
  category: string;
  price: string;
  onSelect: () => void;
  photoLabel: string;
  action: ReactNode;
  disabled?: boolean;
  eager?: boolean;
  status?: string;
};

export default function MenuCard(p: Props) {
  return (
    <article className="food-card">
      <button
        type="button"
        className="food-photo"
        aria-label={p.photoLabel}
        disabled={p.disabled}
        onClick={p.onSelect}
      >
        {p.image ? (
          <img
            src={p.image}
            alt={p.name}
            loading={p.eager ? "eager" : "lazy"}
          />
        ) : (
          <Flame size={48} />
        )}
        {p.status && <span className="catalog-status">{p.status}</span>}
      </button>
      <div className="food-body">
        <div className="food-kind">{p.category}</div>
        <h3>{p.name}</h3>
        <p>{p.description}</p>
        <div className="food-bottom">
          <strong>{p.price}</strong>
          {p.action}
        </div>
      </div>
    </article>
  );
}
