import type { ReactNode } from "react";
import { accountLabel } from "../../format";
import type { Account, Category, HistoryQuery, Person, Rule } from "../../types";
import { CategoryMiniGrid, MiniTile } from "../../ui/CategoryMiniGrid";
import { lookVars, MOVIMIENTO_LOOK } from "../../ui/categoryColors";
import { Icon } from "../../ui/icons";
import { Button, Initial, Sheet } from "../../ui/primitives";
import { MOVIMIENTO } from "../classify/parts";

/** Filtros del Historial (F1): búsqueda, periodo y cuatro botones que abren su hoja. */

export type FilterKind = "category" | "account" | "person" | "origin";

export interface Lookups {
  categories: Category[];
  persons: Person[];
  accounts: Account[];
  rules: Rule[];
}

const NAMES: Record<FilterKind, string> = { category: "Categoría", account: "Cuenta", person: "Persona", origin: "Origen" };

/** Lo que dice un botón de filtro activo, o null si no hay filtro. */
export function filterValue(kind: FilterKind, q: HistoryQuery, l: Lookups): string | null {
  const v = q[kind];
  if (!v) return null;
  if (kind === "category") return v === "transfer" ? MOVIMIENTO : (l.categories.find((c) => c.id === v)?.name ?? null);
  if (kind === "account") return accountLabel(v);
  if (kind === "person") return l.persons.find((p) => p.id === v)?.name ?? null;
  if (v === "user") return "Tú";
  const rule = l.rules.find((r) => `rule:${r.id}` === v);
  return rule ? `«${rule.concept}»` : null;
}

export function SearchField(props: { value: string; onChange: (v: string) => void }) {
  return (
    <div className="hsearch">
      <input
        className="field"
        type="search"
        placeholder="Buscar"
        aria-label="Buscar por comercio o concepto"
        autoComplete="off"
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
      />
      {props.value && (
        <button type="button" className="qx" aria-label="Borrar búsqueda" onClick={() => props.onChange("")}>
          ×
        </button>
      )}
    </div>
  );
}

export function FilterButtons(props: { query: HistoryQuery; lookups: Lookups; onOpen: (k: FilterKind) => void }) {
  return (
    <div className="fchips">
      {(Object.keys(NAMES) as FilterKind[]).map((k) => {
        const value = filterValue(k, props.query, props.lookups);
        const look = k === "category" && value ? (props.query.category === "transfer" ? MOVIMIENTO_LOOK : (props.lookups.categories.find((c) => c.id === props.query.category) ?? null)) : null;
        return (
          <button
            key={k}
            type="button"
            className={`fchip${value ? " on" : ""}${look ? " cat" : ""}`}
            style={look ? lookVars(look) : undefined}
            onClick={() => props.onOpen(k)}
          >
            {look && <Icon name={look.icon} size={18} />}
            <span>{value ?? NAMES[k]}</span>
            <Icon name="abajo" size={14} />
          </button>
        );
      })}
    </div>
  );
}

function Row(props: { on: boolean; lead?: ReactNode; label: string; sub?: string; onPick: () => void }) {
  return (
    <button type="button" className={`picker-row${props.on ? " current" : ""}`} aria-pressed={props.on} onClick={props.onPick}>
      {props.lead}
      <span className="picker-name">{props.label}</span>
      {props.sub && <span className="picker-sub">{props.sub}</span>}
    </button>
  );
}

/** La hoja de un filtro. Elegir cierra la hoja; "" quita el filtro. */
export function FilterSheet(props: {
  kind: FilterKind;
  query: HistoryQuery;
  lookups: Lookups;
  onPick: (v: string) => void;
  onClose: () => void;
}) {
  const { kind, lookups: l, onPick } = props;
  const current = props.query[kind] ?? "";
  const clear = current && (
    <Button className="btn-block" onClick={() => onPick("")}>
      {kind === "category" ? "Todas las categorías" : kind === "account" ? "Todas las cuentas" : kind === "person" ? "Todas las personas" : "Todos los orígenes"}
    </Button>
  );
  let body: ReactNode;
  if (kind === "category") {
    const of = (k: Category["kind"]) => l.categories.filter((c) => c.kind === k);
    body = (
      <>
        <span className="lbl">Gastos</span>
        <CategoryMiniGrid categories={of("expense")} selected={current} onPick={(c) => onPick(c.id)} />
        <span className="lbl">Ingresos</span>
        <CategoryMiniGrid categories={of("income")} selected={current} onPick={(c) => onPick(c.id)} />
        <div className="grid mini">
          <MiniTile name={MOVIMIENTO} look={MOVIMIENTO_LOOK} on={current === "transfer"} wide onPick={() => onPick("transfer")} />
        </div>
      </>
    );
  } else if (kind === "account") {
    body = (
      <div className="picker-list">
        {l.accounts.map((a) => (
          <Row key={a.name} on={current === a.name} lead={<span className="picker-icon"><Icon name="banco" /></span>} label={accountLabel(a.name)} onPick={() => onPick(a.name)} />
        ))}
      </div>
    );
  } else if (kind === "person") {
    body = (
      <div className="picker-list">
        {l.persons.map((p) => (
          <Row key={p.id} on={current === p.id} lead={<Initial name={p.name} />} label={p.name} onPick={() => onPick(p.id)} />
        ))}
      </div>
    );
  } else {
    body = (
      <div className="picker-list">
        <Row on={current === "user"} label="Tú" sub="lo que clasificaste a mano" onPick={() => onPick("user")} />
        {l.rules.map((r) => (
          <Row
            key={r.id}
            on={current === `rule:${r.id}`}
            lead={<span className="picker-icon cat" style={lookVars(r.category_look)}><Icon name={r.category_look.icon} /></span>}
            label={`Regla «${r.concept}»`}
            sub={`→ ${r.category}${r.active ? "" : " · desactivada"}`}
            onPick={() => onPick(`rule:${r.id}`)}
          />
        ))}
      </div>
    );
  }
  return (
    <Sheet title={NAMES[kind]} label={NAMES[kind]} onClose={props.onClose}>
      {body}
      {clear}
    </Sheet>
  );
}
