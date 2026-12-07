import type { AllocationBody, ClassifyBody, TxState } from "../../types";
import { targetLabel, type Target } from "./parts";
import type { Who } from "./people";

/**
 * Lo que se manda a POST /transactions/{id}/classify. Lo usan Clasificar y Reclasificar,
 * para que las dos tarjetas guarden exactamente igual.
 */

export function categoryBody(o: {
  income: boolean;
  target: Target;
  exceptional: boolean;
  refund: boolean;
  /** Crear regla: el concepto exacto lo pone la API; aquí solo va si lleva el importe. */
  rule: { withAmount: boolean } | null;
  /** Personas que se conservan al reclasificar (en Clasificar, ninguna). */
  keep: AllocationBody[];
}): ClassifyBody {
  if (o.target.kind === "transfer") return { type: "transfer", category_id: null, is_exceptional: false, is_refund: false };
  return {
    type: o.income ? "income" : "expense",
    category_id: o.target.category.id,
    is_exceptional: !o.income && o.exceptional,
    is_refund: o.income && o.refund,
    ...(o.rule ? { rule: { with_amount: o.rule.withAmount } } : {}),
    ...(o.keep.length ? { allocations: o.keep } : {}),
  };
}

/** Un Bizum de o a una persona: el importe entero, sin categoría. */
export function personBody(income: boolean, who: Who, amountAbs: string): ClassifyBody {
  return {
    type: income ? "income" : "expense",
    category_id: null,
    is_exceptional: false,
    is_refund: false,
    allocations: [{ kind: "person_payment", amount: amountAbs, ...(who.id ? { person_id: who.id } : { person_name: who.name }) }],
  };
}

/** La división de hoy. Un pago a una persona sin categoría no es una división: al tocar una
 * categoría deja de ser de esa persona. */
export function keepAllocations(state: TxState): AllocationBody[] {
  if (state.category_id === null && state.type !== "transfer") return [];
  return state.persons.map((p) => ({ kind: p.kind, amount: p.amount, person_id: p.id }));
}

const personKey = (id: string | undefined, kind: string, amount: string) => `${id}|${kind}|${Number(amount).toFixed(2)}`;

/** Guardar esto no cambiaría nada: Reclasificar no lo manda y no deja evento. */
export function isUnchanged(state: TxState, body: ClassifyBody): boolean {
  if (state.status !== "classified" || body.rule) return false; // crear una regla siempre es un cambio
  if (state.type !== body.type || state.category_id !== body.category_id) return false;
  if (state.is_exceptional !== body.is_exceptional || state.is_refund !== body.is_refund) return false;
  const now = state.persons.map((p) => personKey(p.id, p.kind, p.amount)).sort();
  const next = (body.allocations ?? []).map((a) => personKey(a.person_id, a.kind, a.amount)).sort();
  return now.length === next.length && now.every((k, i) => k === next[i]);
}

/** Por qué no se puede abrir Dividir, o null si se puede. Una devolución con personas la convertiría
 * en un ingreso normal: la API tampoco la acepta. */
export function splitBlocked(rule: boolean, refund: boolean): string | null {
  if (rule) return "Una regla no puede repartir con personas";
  if (refund) return "Una devolución no se reparte con personas";
  return null;
}

/** El texto de la píldora: «Comer fuera · excepcional», «Suscripciones · regla creada, solo 2,99 €».
 * `amount` es el importe del movimiento ya formateado y en positivo. */
export function pickLabel(target: Target, body: ClassifyBody, amount: string): string {
  return (
    targetLabel(target) +
    (body.is_exceptional ? " · excepcional" : "") +
    (body.is_refund ? " · devolución" : "") +
    (body.rule ? ` · regla creada${body.rule.with_amount ? `, solo ${amount}` : ""}` : "")
  );
}

/** Por qué no se puede marcar Devolución en Reclasificar, o null. Un ingreso repartido con
 * personas no es una devolución: la API lo rechaza. */
export function refundBlocked(keptPersons: number): string | null {
  return keptPersons > 0 ? "quita antes el reparto en Dividir" : null;
}
