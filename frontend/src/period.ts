import { MONTHS } from "./format";
import { money } from "./money";
import type { Period } from "./types";

/**
 * Textos del Inicio a partir de las fechas que devuelve /home ("YYYY-MM-DD").
 * El rango de cada periodo lo calcula la API; aquí solo se le pone nombre.
 */

const LONG = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];

function ymd(iso: string): [number, number, number] {
  const [y, m, d] = iso.split("-").map(Number);
  return [y, m - 1, d];
}

const lastDay = (y: number, m: number) => new Date(Date.UTC(y, m + 1, 0)).getUTCDate();

/** "9–15 nov", "27 oct – 2 nov" o, si es un solo día, "2 nov". */
function span(from: string, to: string): string {
  const [, ma, da] = ymd(from);
  const [, mb, db] = ymd(to);
  if (from === to) return `${da} ${MONTHS[ma]}`;
  return ma === mb ? `${da}–${db} ${MONTHS[mb]}` : `${da} ${MONTHS[ma]} – ${db} ${MONTHS[mb]}`;
}

/** Nombre corto para el selector en una fila. */
export function periodLabel(period: Period, from: string, to: string): string {
  const [y, m] = ymd(from);
  if (period === "week") return span(from, to);
  if (period === "month") return `${MONTHS[m]} ${String(y).slice(2)}`;
  if (period === "year") return String(y);
  return `${MONTHS[m]} ${String(y).slice(2)} – hoy`;
}

/** Nombre largo: filtro del Historial y cabecera de las barras de un mes. */
export function periodName(period: Period, from: string, to: string): string {
  const [y, m] = ymd(from);
  if (period === "week") return span(from, to);
  if (period === "month") return `${LONG[m]} ${y}`;
  if (period === "year") return String(y);
  return "todo";
}

/** Con qué se compara: el periodo entero por su nombre, o el tramo si está recortado. */
export function compareLabel(period: Period, from: string, to: string): string {
  const [y, m, d] = ymd(from);
  const [, mt, dt] = ymd(to);
  if (period === "week") return `Comparado con ${span(from, to)}`;
  if (period === "month") return `Comparado con ${dt === lastDay(y, m) ? LONG[m] : span(from, to)}`;
  if (mt === 11 && dt === 31) return `Comparado con ${y}`;
  return `Comparado con ${d} ${MONTHS[m]} – ${dt} ${MONTHS[mt]} ${y}`;
}

/** "Octubre tiene 3 sin clasificar". */
export function previousName(period: Period, from: string): string {
  const [y, m] = ymd(from);
  if (period === "week") return "La semana anterior";
  if (period === "month") return LONG[m].charAt(0).toUpperCase() + LONG[m].slice(1);
  return String(y);
}

/** "7 sin clasificar en noviembre". */
export function pendingWhere(period: Period, from: string, isCurrent: boolean): string {
  const [y, m] = ymd(from);
  if (period === "week") return isCurrent ? "esta semana" : "esa semana";
  if (period === "month") return `en ${LONG[m]}`;
  if (period === "year") return `en ${y}`;
  return "en total";
}

/** "92,90 € menos (−7 %)", en céntimos. El porcentaje solo con `pct` y si había algo antes. */
export function diffText(cur: number, prev: number, pct: boolean): string {
  const d = cur - prev;
  if (d === 0) return "igual";
  let s = `${money(d)} ${d > 0 ? "más" : "menos"}`;
  if (pct && prev > 0) s += ` (${d > 0 ? "+" : "−"}${Math.round((Math.abs(d) / prev) * 100)} %)`;
  return s;
}

/** "+2.150,00 €" o "−53,93 €" para las cajas. */
export function diffShort(cur: number, prev: number): string {
  const d = cur - prev;
  return d === 0 ? "igual" : `${d > 0 ? "+" : "−"}${money(d)}`;
}

/** Un día antes del inicio (‹) o uno después del final (›): la API sabe a qué periodo cae. */
export function shiftDay(from: string, to: string, dir: -1 | 1): string {
  const [y, m, d] = ymd(dir < 0 ? from : to);
  return new Date(Date.UTC(y, m, d + dir)).toISOString().slice(0, 10);
}
