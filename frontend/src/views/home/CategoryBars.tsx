import { amount } from "../../money";
import type { HomeCategory } from "../../types";
import { categoryVars } from "../../ui/categoryColors";
import { Icon } from "../../ui/icons";

const cents = (s: string) => Math.round(Number(s) * 100);

/**
 * Ancho de cada tramo en % de la categoría mayor. El total manda: si una devolución deja
 * la parte normal en negativo, la barra mide el total y es toda excepcional; si el total
 * no es positivo, no hay barra.
 */
export function barWidths(rows: HomeCategory[]): { normal: number; exceptional: number }[] {
  const max = Math.max(0, ...rows.map((r) => cents(r.total)));
  return rows.map((r) => {
    const total = cents(r.total);
    if (total <= 0 || max === 0) return { normal: 0, exceptional: 0 };
    const normal = Math.min(Math.max(0, cents(r.normal)), total);
    return { normal: (normal / max) * 100, exceptional: ((total - normal) / max) * 100 };
  });
}

/** Barras por categoría (guía: Barras por categoría, E1): tono de la categoría, excepcional al 45 %. */
export function CategoryBars(props: { rows: HomeCategory[]; title: string; loading: boolean; onPick: (id: string) => void }) {
  const { rows } = props;
  const widths = barWidths(rows);
  const anyExceptional = rows.some((r) => cents(r.exceptional) > 0);
  const sum = rows.reduce((a, r) => a + cents(r.total), 0);
  return (
    <section className={`home-sect${props.loading ? " loading" : ""}`}>
      <div className="shead">
        <h2>{props.title}</h2>
        {anyExceptional && <Legend />}
      </div>
      <div className="cbars">
        {rows.length === 0 && <p className="cbars-empty">Sin gasto clasificado</p>}
        {rows.map((r, i) => {
          const total = cents(r.total);
          return (
            <button
              key={r.name}
              type="button"
              className="crow cat"
              style={categoryVars(r.color)}
              aria-label={`${r.name}, ${amount(total)}. Ver en el historial`}
              onClick={() => props.onPick(r.id)}
            >
              <span className="cname">
                <Icon name={r.icon} size={18} />
                {r.name}
              </span>
              <span className="ctrack" aria-hidden="true">
                {widths[i].normal > 0 && <i className="n" style={{ width: `${widths[i].normal}%` }} />}
                {widths[i].exceptional > 0 && <i className="e" style={{ width: `${widths[i].exceptional}%` }} />}
              </span>
              <span className="cval">{amount(total)}</span>
              <span className="chev" aria-hidden="true">
                ›
              </span>
            </button>
          );
        })}
        {rows.length > 0 && (
          <div className="ctot">
            <span>Total</span>
            <span>{amount(sum)}</span>
          </div>
        )}
      </div>
    </section>
  );
}

/** Leyenda normal / excepcional. En las barras, en gris (cada barra lleva su tono); en la gráfica, en ftalo. */
export function Legend({ accent = false }: { accent?: boolean }) {
  return (
    <span className={`legend${accent ? " accent" : ""}`}>
      <span>
        <i className="sw n" />
        normal
      </span>
      <span>
        <i className="sw e" />
        excepcional
      </span>
    </span>
  );
}
