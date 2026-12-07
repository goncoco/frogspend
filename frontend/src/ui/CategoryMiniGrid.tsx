import type { CSSProperties } from "react";
import type { Category, CategoryLook } from "../types";
import { categoryVars } from "./categoryColors";
import { Icon } from "./icons";

/** Una casilla de la cuadrícula mini (guía: Hoja de categoría para filtrar). La elegida, con el estilo de pista. */
export function MiniTile(props: { name: string; look: CategoryLook; on: boolean; wide?: boolean; onPick: () => void }) {
  return (
    <button
      type="button"
      className={`tile cat${props.wide ? " wide" : ""}${props.on ? " hint" : ""}`}
      style={categoryVars(props.look.color) as CSSProperties}
      aria-pressed={props.on}
      onClick={props.onPick}
    >
      <Icon name={props.look.icon} size={17} />
      <span>{props.name}</span>
    </button>
  );
}

/** La cuadrícula mini de unas categorías, en su orden. Tocar una elige. */
export function CategoryMiniGrid(props: { categories: Category[]; selected: string | null; onPick: (c: Category) => void }) {
  return (
    <div className="grid mini">
      {[...props.categories]
        .sort((a, b) => a.position - b.position)
        .map((c) => (
          <MiniTile key={c.id} name={c.name} look={c} on={props.selected === c.id} onPick={() => props.onPick(c)} />
        ))}
    </div>
  );
}
