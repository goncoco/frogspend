import { eur } from "../../../format";
import type { ReapplyPreview, Rule } from "../../../types";

/** Textos de Ajustes › Reglas (prototipo v3 de reglas exactas). */

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** «→ Super · 4 movimientos», «→ Suscripciones · solo 2,99 € · 1 movimiento». */
export function ruleLine(r: Rule): string {
  const amount = r.amount ? ` · solo ${eur(r.amount).slice(1)}` : "";
  return `→ ${r.category}${amount} · ${plural(r.count, "movimiento", "movimientos")}`;
}

const changing = (p: ReapplyPreview, includeManual: boolean) => p.by_rule + (includeManual ? p.manual.length : 0);

export function reapplyTitle(p: ReapplyPreview, includeManual: boolean, category: string): string {
  const n = changing(p, includeManual);
  if (n === 0) return "No cambiaría ninguno";
  return `${n === 1 ? "Cambiaría" : "Cambiarían"} ${n} a ${category}`;
}

/** «4 de Compras, 1 de Regalos.» más el recordatorio de que solo cambia la categoría. */
export function reapplyBreakdown(p: ReapplyPreview, includeManual: boolean): string {
  const counts = new Map(p.by_category.map((c) => [c.category, c.count]));
  if (includeManual) for (const m of p.manual) counts.set(m.category, (counts.get(m.category) ?? 0) + 1);
  if (counts.size === 0) return "";
  const parts = [...counts].sort((a, b) => b[1] - a[1]).map(([c, n]) => `${n} de ${c}`);
  return `${parts.join(", ")}. Si están divididos o son excepcionales, siguen igual: solo cambia la categoría.`;
}

export function reapplyNotes(p: ReapplyPreview, category: string): string {
  const out: string[] = [];
  if (p.never)
    out.push(`Nunca se tocan: ${plural(p.never, "devolución, Movimiento o pago a persona", "devoluciones, Movimientos o pagos a personas")}.`);
  if (p.other_sign) {
    const what = p.kind === "expense" ? ["es un ingreso", "son ingresos"] : ["es un gasto", "son gastos"];
    out.push(`${p.other_sign} ${p.other_sign === 1 ? what[0] : what[1]}.`);
  }
  if (p.other) out.push(`${p.other} ${p.other === 1 ? "lo gana" : "los gana"} otra regla con importe.`);
  if (p.same) out.push(`Ya están en ${category}: ${p.same}.`);
  return out.join(" ");
}

/** Lo que se escribe en «Solo si el importe es» («2,99», «1.234,50» o «2.99») como lo quiere la API, o null. */
export function toApiAmount(text: string): string | null {
  const t = text.trim();
  const plain = t.includes(",") ? t.replace(/\./g, "").replace(",", ".") : t;
  if (!/^\d+(\.\d{1,2})?$/.test(plain) || Number(plain) <= 0) return null;
  return Number(plain).toFixed(2);
}

export function fromApiAmount(amount: string): string {
  return amount.replace(".", ",");
}

export function undoText(undone: number, skipped: number): string {
  if (!skipped) return "Deshecho en bloque";
  return `Deshecho en bloque · ${skipped} no, ${skipped === 1 ? "lo" : "los"} cambiaste después`;
}
