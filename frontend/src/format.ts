import type { Tx } from "./types";

// A mano en vez de Intl: es-ES no agrupa los números de cuatro cifras ("1234,56") y
// los nombres de mes y día cambian entre navegadores. Así se ve igual en todas partes.
const DAYS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
export const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

/** "−80,00 €" (U+2212) o "+20,00 €", con puntos de miles. */
export function eur(amount: string | number): string {
  const n = Number(amount);
  const [int, dec] = Math.abs(n).toFixed(2).split(".");
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${n < 0 ? "−" : "+"}${grouped},${dec} €`;
}

function parseDay(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

/** "martes 10 nov · hace 2 días · 21:47". El año solo aparece si no es el actual. */
export function dayLine(bookedAt: string, bookedTime: string | null, today: Date): string {
  const day = parseDay(bookedAt);
  const midnight = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const diff = Math.round((midnight.getTime() - day.getTime()) / 86_400_000);
  const ago = diff === 0 ? "hoy" : diff === 1 ? "ayer" : diff > 1 ? `hace ${diff} días` : `dentro de ${-diff} días`;
  const year = day.getFullYear() === today.getFullYear() ? "" : ` ${day.getFullYear()}`;
  const parts = [`${DAYS[day.getDay()]} ${day.getDate()} ${MONTHS[day.getMonth()]}${year}`, ago];
  if (bookedTime) parts.push(bookedTime.slice(0, 5));
  return parts.join(" · ");
}

/** "viernes 13 nov": la fecha de hoy en las hojas de la ficha. */
export function longDay(day: Date): string {
  return `${DAYS[day.getDay()]} ${day.getDate()} ${MONTHS[day.getMonth()]}`;
}

/** Fecha corta para la lista: "lun 5 ene". */
/** El día que se enseña: cuándo pagaste si el banco lo da aparte (Revolut), si no el del cargo. */
export function paidDay(tx: { booked_at: string; paid_on: string | null }): string {
  return tx.paid_on ?? tx.booked_at;
}

export function shortDay(bookedAt: string): string {
  const day = parseDay(bookedAt);
  return `${DAYS[day.getDay()].slice(0, 3)} ${day.getDate()} ${MONTHS[day.getMonth()]}`;
}

export function accountLabel(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1);
}

export function merchant(tx: Pick<Tx, "counterparty" | "title" | "description_raw">): string {
  return tx.counterparty ?? tx.title ?? tx.description_raw;
}

/** Origen → destino: "Tú → Mercadona" en un gasto, "Ana García → Tú" en un ingreso. */
export function route(tx: Tx): string {
  return Number(tx.amount_eur) < 0 ? `Tú → ${merchant(tx)}` : `${merchant(tx)} → Tú`;
}
