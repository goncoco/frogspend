/**
 * Importes en céntimos enteros para la hoja Dividir y las acciones de la ficha: así
 * 80 € entre tres no deja céntimos perdidos por coma flotante.
 */

/** "26,67", "26.67" o "1.234,56" → céntimos. Vacío = 0. NaN si no es un importe positivo. */
export function parseAmount(s: string): number {
  let t = s.replace(/[\s€]/g, "");
  if (!t) return 0;
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(t)) return NaN;
  return Math.round(Number(t) * 100);
}

/** Céntimos → "26.67", como los espera la API. */
export function toApi(cents: number): string {
  return (cents / 100).toFixed(2);
}

/** Céntimos → "26,67 €", sin signo. */
export function money(cents: number): string {
  const [int, dec] = (Math.abs(cents) / 100).toFixed(2).split(".");
  return `${int.replace(/\B(?=(\d{3})+(?!\d))/g, ".")},${dec} €`;
}

/** Cifra del Inicio en tinta: sin signo si es positiva, con "−" si una devolución la deja en negativo. */
export function amount(cents: number): string {
  return (cents < 0 ? "−" : "") + money(cents);
}

/** Saldo en color con su signo: "+" si va en verde, "−" (U+2212) si va en rojo, nada si es gris.
 * El signo sigue al color, no al número: en Personas el color depende de quién mira. */
export function signedMoney(cents: number, tone: string): string {
  const sign = tone === "pos" ? "+" : tone === "neg" ? "−" : "";
  return sign + money(cents);
}

/** Importe de cada persona a partes iguales. Con `includeMe`, tú cuentas como una parte más y
 * te quedas el céntimo que sobra; sin ti (un ingreso), el resto va a la primera persona. */
export function equalSplit(totalCents: number, n: number, includeMe: boolean): number[] {
  if (n <= 0) return [];
  const parts = includeMe ? n + 1 : n;
  const each = Math.floor(totalCents / parts);
  const out = Array.from({ length: n }, () => each);
  if (!includeMe) out[0] += totalCents - each * n;
  return out;
}

/** Lo que queda para ti y el primer error que impide guardar, con el texto que se enseña. */
export function splitCalc(totalCents: number, rows: { name: string; cents: number }[]): { mine: number; error: string | null } {
  let sum = 0;
  const seen = new Set<string>();
  for (const r of rows) {
    if (Number.isNaN(r.cents)) return { mine: totalCents - sum, error: `El importe de ${r.name} no es un número` };
    if (!r.cents) return { mine: totalCents - sum, error: `Falta el importe de ${r.name}` };
    if (seen.has(r.name)) return { mine: totalCents - sum, error: `${r.name} está dos veces` };
    seen.add(r.name);
    sum += r.cents;
  }
  const mine = totalCents - sum;
  if (!rows.length) return { mine, error: "Añade a alguien con + Persona" };
  if (mine < 0)
    return { mine, error: `Te pasas ${money(-mine)}: la división suma ${money(sum)} y el movimiento es de ${money(totalCents)}` };
  return { mine, error: null };
}
