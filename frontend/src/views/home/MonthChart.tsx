import { useRef } from "react";
import { amount, signedMoney } from "../../money";
import { periodName } from "../../period";
import type { HomeMonth } from "../../types";
import { Icon } from "../../ui/icons";
import { Button } from "../../ui/primitives";
import { Legend } from "./CategoryBars";

const cents = (s: string) => Math.round(Number(s) * 100);
const INITIALS = ["E", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"];
const STEPS = [10000, 20000, 25000, 50000, 100000, 200000, 250000, 500000];

/** Paso redondo de las líneas guía (céntimos): el primero que deja cuatro líneas o menos. */
export function niceStep(max: number): number {
  return STEPS.find((s) => max / s <= 4) ?? Math.ceil(max / 4 / 100000) * 100000;
}

const whole = (c: number) => String(Math.round(Math.abs(c) / 100)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");

/** Esquinas de arriba redondeadas (4 px) y abajo cuadradas, apoyadas en la línea base. */
const topRounded = (x: number, y: number, w: number, h: number) => {
  const r = Math.min(4, h, w / 2);
  return `M${x},${y + h}V${y + r}q0,-${r} ${r},-${r}h${w - 2 * r}q${r},0 ${r},${r}V${y + h}z`;
};

/** Columna más cercana a una x del viewBox: con 23 meses cada una mide unos 14 px y no hace
 * falta acertar con el dedo. */
export function nearestSlot(x: number, pl: number, band: number, n: number): number {
  return Math.max(0, Math.min(n - 1, Math.floor((x - pl) / band)));
}

interface Slot {
  month: string; // "2026-03"
  data: HomeMonth | null; // null = mes futuro
}

/**
 * Gasto por mes de Año y Total (guía: Gasto por mes). Columnas de normal más excepcional en
 * dos pasos de ftalo. Tocar un mes lo selecciona; tocarlo otra vez lo quita.
 */
export function MonthChart(props: {
  months: HomeMonth[];
  year: number | null; // Año: doce huecos; Total: null
  selected: string | null;
  onSelect: (month: string | null) => void;
  onOpen: (month: string) => void;
}) {
  const byMonth = new Map(props.months.map((m) => [m.month, m]));
  const slots: Slot[] = props.year
    ? INITIALS.map((_, i) => {
        const key = `${props.year}-${String(i + 1).padStart(2, "0")}`;
        return { month: key, data: byMonth.get(key) ?? null };
      })
    : props.months.map((m) => ({ month: m.month, data: m }));

  const height = (m: HomeMonth | null) => (m ? Math.max(0, cents(m.normal)) + Math.max(0, cents(m.exceptional)) : 0);
  const step = niceStep(Math.max(0, ...slots.map((s) => height(s.data))));
  const top = Math.max(step, Math.ceil(Math.max(0, ...slots.map((s) => height(s.data))) / step) * step);
  const W = 360, pl = 34, pr = 2, pt = 8, ph = 140, base = pt + ph;
  const band = (W - pl - pr) / Math.max(1, slots.length);
  const cw = Math.min(24, band - 3);
  const y = (v: number) => base - (v / top) * ph;
  const sel = slots.find((s) => s.month === props.selected && s.data) ?? null;
  const svgRef = useRef<SVGSVGElement>(null);
  const withData = slots.filter((s) => s.data);
  const at = sel ? withData.indexOf(sel) : -1;
  const toggle = (s: Slot) => props.onSelect(sel?.month === s.month ? null : s.month);
  const touch = (clientX: number) => {
    const box = svgRef.current?.getBoundingClientRect();
    if (!box || !box.width) return;
    const slot = slots[nearestSlot(((clientX - box.left) / box.width) * W, pl, band, slots.length)];
    if (slot?.data) toggle(slot);
  };
  const anyPending = slots.some((s) => s.data && s.data.pending_count > 0);

  const ticks = [];
  for (let v = 0; v <= top; v += step) ticks.push(v);

  return (
    <section className="home-sect">
      <div className="shead">
        <h2>Gasto por mes</h2>
        <Legend accent />
      </div>
      <div className="mchart">
        <div className="msel">
          {sel?.data ? (
            <>
              <button type="button" className="marrow" aria-label="Mes anterior" disabled={at <= 0} onClick={() => props.onSelect(withData[at - 1].month)}>
                <Icon name="izq" size={18} />
              </button>
              <div className="mt">
                <b>{periodName("month", `${sel.month}-01`, "")}</b>
                <small>
                  Ahorro <Saving value={sel.data.saving} /> · excepcional {amount(cents(sel.data.exceptional))}
                  {sel.data.pending_count > 0 && ` · ${sel.data.pending_count} sin clasificar`}
                </small>
              </div>
              <button type="button" className="marrow" aria-label="Mes siguiente" disabled={at >= withData.length - 1} onClick={() => props.onSelect(withData[at + 1].month)}>
                <Icon name="der" size={18} />
              </button>
              <Button round onClick={() => props.onOpen(sel.month)}>
                Ver mes ›
              </Button>
            </>
          ) : (
            <small className="mhint">Toca un mes para ver su ahorro y sus categorías</small>
          )}
        </div>
        <svg ref={svgRef} viewBox={`0 0 ${W} ${base + 30}`} role="group" aria-label="Gasto por mes">
          {ticks.map((v) => (
            <g key={v} aria-hidden="true">
              <line x1={pl} x2={W} y1={y(v)} y2={y(v)} className="grid" />
              <text x={pl - 6} y={y(v) + 4} textAnchor="end" className="tick">
                {v === 0 ? "0" : whole(v)}
              </text>
            </g>
          ))}
          {slots.map((s, i) => {
            const x = pl + i * band + (band - cw) / 2;
            const cx = pl + i * band + band / 2;
            const m = s.data;
            const hn = m ? (Math.max(0, cents(m.normal)) / top) * ph : 0;
            const he = m ? (Math.max(0, cents(m.exceptional)) / top) * ph : 0;
            const isSel = sel?.month === s.month;
            const [yy, mm] = s.month.split("-").map(Number);
            return (
              <g key={s.month} className={sel && !isSel ? "dim" : undefined}>
                {hn > 0 && (he > 0 ? <rect x={x} y={base - hn} width={cw} height={hn} className="n" /> : <path d={topRounded(x, base - hn, cw, hn)} className="n" />)}
                {he > 0 && <path d={topRounded(x, base - hn - (hn > 0 ? 2 : 0) - he, cw, he)} className="e" />}
                {props.year ? (
                  <text x={cx} y={base + 15} textAnchor="middle" className={isSel ? "tick on" : "tick"} aria-hidden="true">
                    {INITIALS[mm - 1]}
                  </text>
                ) : (
                  mm === 1 && (
                    <text x={pl + i * band} y={base + 15} className="tick" aria-hidden="true">
                      {yy}
                    </text>
                  )
                )}
                {m && m.pending_count > 0 && <circle cx={cx} cy={base + (props.year ? 24 : 22)} r={3} className="pend" />}
                {m && (
                  <rect
                    x={pl + i * band}
                    y={0}
                    width={band}
                    height={base + 28}
                    className="hit"
                    role="button"
                    tabIndex={0}
                    aria-pressed={isSel}
                    aria-label={`${periodName("month", `${s.month}-01`, "")}: ${amount(cents(m.normal))} normal, ${amount(cents(m.exceptional))} excepcional`}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        toggle(s);
                      }
                    }}
                  />
                )}
              </g>
            );
          })}
          {/* Para el dedo, toda la gráfica: elige la columna más cercana. Las de arriba quedan para el teclado */}
          <rect
            x={pl}
            y={0}
            width={W - pl}
            height={base + 28}
            className="touch"
            aria-hidden="true"
            onClick={(e) => touch(e.clientX)}
          />
        </svg>
        {anyPending && (
          <p className="mnote">
            <i className="dot" />
            tiene pendientes
          </p>
        )}
      </div>
    </section>
  );
}

/** Ahorro con su signo y su color, o "0,00 €" en tinta. */
export function Saving({ value }: { value: string }) {
  const c = cents(value);
  const tone = c > 0 ? "pos" : c < 0 ? "neg" : "";
  return <span className={tone || undefined}>{signedMoney(c, tone)}</span>;
}
