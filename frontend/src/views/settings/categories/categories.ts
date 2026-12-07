/** Textos de Ajustes › Categorías (prototipo `docs/estilo/prototipo-categorias.html`). Funciones puras. */
import { COLORS } from "../../../ui/categoryColors";

export interface Usage {
  movements: number;
  rules: number;
  entries: number;
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const movs = (n: number) => plural(n, "movimiento", "movimientos");
const rules = (n: number) => plural(n, "regla", "reglas");
const entries = (n: number) => plural(n, "apunte de Personas", "apuntes de Personas");

/** «36 movimientos · 1 regla · 2 de Personas» en la lista (`short`), con «apuntes de Personas» en la hoja. */
export function usageLine(u: Usage, short: boolean): string {
  const parts: string[] = [];
  if (u.movements) parts.push(movs(u.movements));
  if (u.rules) parts.push(rules(u.rules));
  if (u.entries) parts.push(short ? `${u.entries} de Personas` : entries(u.entries));
  if (parts.length) return parts.join(" · ");
  return short ? "Sin usar" : "Sin movimientos, reglas ni apuntes";
}

export const inUse = (u: Usage) => u.movements + u.rules + u.entries > 0;

/** La pregunta de la hoja de destino. */
export function destQuestion(u: Usage): string {
  if (u.movements + u.entries === 0) return `¿A dónde pasan sus ${rules(u.rules)}?`;
  if (u.movements + u.entries === 1 && !u.rules) return `¿A dónde pasa su ${u.movements ? "movimiento" : "apunte de Personas"}?`;
  const parts = [u.movements && movs(u.movements), u.entries && entries(u.entries)].filter(Boolean);
  return `¿A dónde pasan sus ${parts.join(" y ")}?`;
}

/** Lo que pasa con lo demás al desactivar. Vacío si solo tiene reglas (la pregunta ya lo dice). */
export function destNote(u: Usage): string {
  const notes: string[] = [];
  if (u.rules && (u.movements || u.entries)) notes.push(u.rules === 1 ? "Su regla pasa también ahí." : `Sus ${u.rules} reglas pasan también ahí.`);
  if (u.entries) notes.push("Los apuntes se mueven con su fecha: ningún saldo cambia.");
  if (u.movements) notes.push("Si están divididos o son excepcionales, siguen igual: solo cambia la categoría.");
  return notes.join(" ");
}

/** «Verde, como Super. Se distinguen por el icono.» si otra de su lado ya tiene ese color. */
export function sameColor(color: string, others: string[]): string {
  const name = COLORS.find((c) => c.id === color)?.name ?? color;
  if (!others.length) return `${name}.`;
  const list = others.length === 1 ? others[0] : `${others.slice(0, -1).join(", ")} y ${others[others.length - 1]}`;
  return `${name}, como ${list}. Se distinguen por el icono.`;
}

/** La píldora al guardar la hoja de una categoría que no se desactiva. */
export function saveMessage(s: { oldName: string; name: string; activated: boolean }): string {
  if (s.activated) return `${s.name} activada`;
  if (s.oldName !== s.name) return `${s.oldName} ahora se llama ${s.name}`;
  return `${s.name} guardada`;
}
