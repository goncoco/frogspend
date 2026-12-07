import { MONTHS } from "../../format";
import { MOVIMIENTO_LOOK, OTROS_LOOK } from "../../ui/categoryColors";
import type { TxEvent, HistoryFilter, HistoryOrigin, HistoryQuery, Tx, TxDetailTx, TxState } from "../../types";

/** Textos del Historial y de la ficha, sacados del estado que devuelve la API. */

const DAYS = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"];

const names = (xs: string[]) => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} y ${xs.at(-1)}` : (xs[0] ?? ""));

/** «Comer fuera · excepcional · con Ana y Juan», «Te pagó Juan», «Devolución · Compras», «Movimiento». */
export function describeState(state: TxState, income: boolean): string {
  if (state.status === "pending") return "Pendiente";
  if (state.type === "transfer") return "Movimiento";
  const who = names(state.persons.map((p) => p.name));
  if (state.category === null) return `${income ? "Te pagó" : "Pago a"} ${who}`;
  let text = (state.is_refund ? "Devolución · " : "") + state.category;
  if (state.is_exceptional) text += " · excepcional";
  if (state.persons.length) text += ` · con ${who}`;
  return text;
}

export function originText(o: HistoryOrigin): string {
  if (o.actor === "rule") return `regla «${o.rule_value}»`;
  return o.actor === "user" ? "tú" : "importado";
}

const MADRID = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/Madrid",
  year: "numeric",
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** Día y hora en Madrid, sin depender del idioma del navegador. */
function madrid(d: Date) {
  const p = Object.fromEntries(MADRID.formatToParts(d).map((x) => [x.type, x.value]));
  const y = Number(p.year), m = Number(p.month) - 1, day = Number(p.day);
  return { y, m, day, key: Date.UTC(y, m, day) / 86_400_000, dow: new Date(Date.UTC(y, m, day)).getUTCDay(), time: `${p.hour}:${p.minute}` };
}

/** «dom 8 nov, 19:03», «hoy, 09:30» o «ayer, 10:00», con el año si no es el actual. */
export function stamp(at: string, today: Date): string {
  const e = madrid(new Date(at));
  const t = madrid(today);
  if (e.key === t.key) return `hoy, ${e.time}`;
  if (e.key === t.key - 1) return `ayer, ${e.time}`;
  return `${DAYS[e.dow]} ${e.day} ${MONTHS[e.m]}${e.y === t.y ? "" : ` ${e.y}`}, ${e.time}`;
}

/** Fecha de una fila: «dom 8 nov», o «20 dic 2025» si no es de este año. */
export function rowDate(bookedAt: string, today: Date): string {
  const [y, m, d] = bookedAt.split("-").map(Number);
  if (y !== today.getFullYear()) return `${d} ${MONTHS[m - 1]} ${y}`;
  return `${DAYS[new Date(y, m - 1, d).getDay()]} ${d} ${MONTHS[m - 1]}`;
}

/** El movimiento de la ficha con la forma de un pendiente, para la tarjeta de Clasificar. La pista
 * de Reclasificar sale del estado actual, no del historial del comercio. */
export function toCardTx(d: TxDetailTx): Tx {
  return {
    id: d.id,
    account: d.account,
    booked_at: d.booked_at,
    booked_time: d.booked_time,
    paid_on: d.paid_on,
    amount_eur: d.amount_eur,
    description_raw: d.description_raw,
    concept: d.concept,
    title: d.title,
    counterparty: d.counterparty,
    type: d.type,
    transfer_group: d.transfer_group,
    hint: null,
    person_like: d.person_like,
    person_hint: d.person_hint,
  };
}

/** Cuántas filas recargar al volver de una ficha: las que había (la API da 200 como mucho). */
export function reloadSize(loaded: number): number {
  return Math.min(200, Math.max(50, loaded));
}

/** El filtro con el que llega una barra del Inicio: la categoría ya viene por su id. */
export function queryFromHome(f: HistoryFilter): HistoryQuery {
  const q: HistoryQuery = f.period === "total" ? { period: "all" } : { period: f.period, day: f.from };
  return { ...q, category: f.category };
}

/** Icono de una fila o de la ficha y el color que lo pinta: la categoría, Movimiento, una persona o la devolución. */
export function stateIcon(item: { state: TxState }): { icon: string; color: string } {
  const s = item.state;
  if (s.type === "transfer") return { icon: MOVIMIENTO_LOOK.icon, color: MOVIMIENTO_LOOK.color };
  if (s.category === null) return { icon: "t-personas", color: OTROS_LOOK.color };
  const look = s.category_look ?? OTROS_LOOK;
  return { icon: s.is_refund ? "devolucion" : look.icon, color: look.color };
}

/** Quién hizo un cambio de la línea de tiempo y, si fue en bloque, por qué. */
export function eventWho(e: TxEvent): string {
  if (e.reason === "undo_bulk") return "Deshecho en bloque";
  if (e.kind === "rule") return `Regla «${e.rule_value}»${e.reason === "reapply" ? ", reaplicada" : ""}`;
  if (e.reason === "deactivate") return `Tú, al desactivar ${e.reason_category}`;
  return "Tú";
}
