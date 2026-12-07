import { accountLabel, MONTHS } from "../../format";
import type { Account } from "../../types";

/** «4 ago», o «30 dic 2025» si no es de este año. */
export function lastDay(iso: string, today: Date): string {
  const [y, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}${y === today.getFullYear() ? "" : ` ${y}`}`;
}

/** Resumen de Ajustes › Importar: hasta dónde llega cada cuenta, la más reciente primero. */
export function accountLine(accounts: Account[], today: Date): string {
  return [...accounts]
    .sort((a, b) => (b.last_booked_at ?? "").localeCompare(a.last_booked_at ?? ""))
    .map((a) => (a.last_booked_at ? `${accountLabel(a.name)} hasta ${lastDay(a.last_booked_at, today)}` : `${accountLabel(a.name)} sin movimientos`))
    .join(" · ");
}

/** El banco a partir del `source` del import («csv_revolut» → Revolut). */
export function bankOf(source: string): string {
  return accountLabel(source.replace(/^csv_/, ""));
}
