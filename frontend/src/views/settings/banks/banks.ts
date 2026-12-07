import { accountLabel, MONTHS } from "../../../format";
import type { Bank, SyncError, SyncResult } from "../../../types";

/** Un texto y si va en rojo (guía: el dato que va mal, en --neg). */
export interface Said {
  text: string;
  bad: boolean;
}

const SOON_DAYS = 7;

function parse(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function daysBetween(from: Date, to: Date): number {
  const a = new Date(from.getFullYear(), from.getMonth(), from.getDate());
  return Math.round((parse(isoOf(to)).getTime() - a.getTime()) / 86_400_000);
}

function isoOf(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** «4 ago». */
function day(iso: string): string {
  const d = parse(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

function addDays(iso: string, n: number): string {
  const d = parse(iso);
  d.setDate(d.getDate() + n);
  return isoOf(d);
}

/** Días que quedan de permiso (negativo si ya caducó), o null si no hay. */
function consentDays(b: Bank, today: Date): number | null {
  return b.consent_until ? daysBetween(today, parse(b.consent_until)) : null;
}

function expired(b: Bank, today: Date): boolean {
  const left = consentDays(b, today);
  return left === null || left < 0;
}

function reason(error: SyncError | null, name: string): string {
  switch (error) {
    case "limite":
      return `${name} ha dicho que hoy no admite más consultas`;
    case "permiso":
      return "El banco no acepta el permiso: reautoriza";
    case "formato":
      return "El banco ha mandado algo que no sé leer y no he guardado nada";
    case "red":
      return "No he podido hablar con el banco";
    default:
      return "Algo ha fallado al sincronizar";
  }
}

function newOnes(n: number): string {
  return n === 0 ? "nada nuevo" : n === 1 ? "1 nuevo" : `${n} nuevos`;
}

function when(iso: string, today: Date): string {
  const diff = daysBetween(parse(iso), today);
  return diff === 0 ? "hoy" : diff === 1 ? "ayer" : `el ${day(iso)}`;
}

/** «Último sync». */
export function lastRunText(b: Bank, today: Date): Said {
  if (expired(b, today)) return { text: "parado", bad: true };
  const run = b.last_run;
  if (!run) return { text: "todavía no", bad: false };
  if (run.ok) return { text: `${when(run.date, today)} · ${newOnes(run.imported)}`, bad: false };
  if (b.failing_days >= 2) {
    const ranToday = daysBetween(parse(run.date), today) === 0;
    if (b.failing_days === 2 && ranToday) return { text: "falló ayer y hoy", bad: true };
    return { text: `falla desde el ${day(addDays(run.date, 1 - b.failing_days))}`, bad: true };
  }
  return { text: `falló ${when(run.date, today)}`, bad: true };
}

/** «Permiso del banco». */
export function consentText(b: Bank, today: Date): Said {
  const left = consentDays(b, today);
  if (left === null) return { text: "sin permiso", bad: true };
  if (left < 0) return { text: `caducó el ${day(b.consent_until!)}`, bad: true };
  if (left === 0) return { text: "caduca hoy", bad: true };
  if (left === 1) return { text: "caduca mañana", bad: true };
  if (left <= SOON_DAYS) return { text: `caduca en ${left} días`, bad: true };
  const y = parse(b.consent_until!).getFullYear();
  return { text: `hasta ${day(b.consent_until!)} ${y}`, bad: false };
}

/** La frase de debajo de los datos: qué pasa y qué hacer. Null si todo va bien. */
export function bankMessage(b: Bank, today: Date): Said | null {
  if (!b.sync_on) return null;
  const name = accountLabel(b.account);
  if (expired(b, today)) return { text: "El sync está parado. Reautoriza y traerá lo que falta.", bad: true };
  const run = b.last_run;
  // Sin salida por la API: lo que falta solo puede venir por CSV
  if (run && !run.ok && run.error === "hueco") {
    return {
      text: "El banco ya no llega hasta tu último movimiento: lo que falta solo puede venir por CSV. Apaga el sync y sube un CSV desde donde lo dejaste.",
      bad: true,
    };
  }
  if (run && !run.ok && run.error === "paginas") {
    return { text: `Hay más movimientos de los que ${name} deja pedir en un día. Apaga el sync y sube un CSV desde donde lo dejaste.`, bad: true };
  }
  if (run && !run.ok && b.failing_days >= 2) {
    const since = b.failing_days === 2 ? "ayer" : `el ${day(addDays(run.date, 1 - b.failing_days))}`;
    return { text: `Falla desde ${since}: ${reason(run.error, name)}. Si mañana sigue igual, prueba a reautorizar.`, bad: true };
  }
  if (run && !run.ok) {
    return { text: `${reason(run.error, name)}. Mañana lo intento otra vez; si vuelve a fallar, lo verás aquí en rojo.`, bad: false };
  }
  const left = consentDays(b, today)!;
  if (left <= SOON_DAYS) {
    return {
      text: `Cada 180 días el banco pide que lo confirmes otra vez. Si no, el sync se para el ${day(b.consent_until!)}.`,
      bad: false,
    };
  }
  return null;
}

/** El resumen de la fila Bancos en Ajustes. */
export function banksSummary(banks: Bank[], today: Date): Said {
  let bad = false;
  const parts = banks.map((b) => {
    const name = accountLabel(b.account);
    if (!b.sync_on) return `${name} por CSV`;
    const left = consentDays(b, today);
    if (left === null || left < 0) {
      bad = true;
      return `${name}: permiso caducado`;
    }
    if (b.last_run && !b.last_run.ok && b.failing_days >= 2) {
      bad = true;
      return `${name} falla desde ${b.failing_days === 2 ? "ayer" : `el ${day(addDays(b.last_run.date, 1 - b.failing_days))}`}`;
    }
    if (left <= SOON_DAYS) {
      bad = true;
      return `${name}: reautoriza en ${left} días`;
    }
    return `${name} al día`;
  });
  return { text: parts.join(" · "), bad };
}

export type EnableSheet =
  | { kind: "ok"; from: string; csvUntil: string | null }
  | { kind: "hueco"; desde: string; faltaDesde: string; faltaHasta: string; ultimo: string }
  | { kind: "csv_hoy" | "sin_permiso" | "sin_movimientos" | "ya_encendido" };

/** Lo que dice la hoja al encender el sync. */
export function enableSheet(b: Bank, _today: Date): EnableSheet {
  const block = b.enable_block;
  if (!block) return { kind: "ok", from: day(b.enable_from!), csvUntil: b.enable_from ? day(addDays(b.enable_from, -1)) : null };
  if (block.code === "hueco") {
    return {
      kind: "hueco",
      desde: day(block.desde),
      faltaDesde: day(block.falta_desde),
      faltaHasta: day(addDays(block.desde, -1)),
      ultimo: day(block.ultimo),
    };
  }
  return { kind: block.code };
}

/** La píldora tras «Sincronizar». */
export function syncedText(account: string, r: SyncResult): string {
  const name = accountLabel(account);
  if (r.ok) return `${name} · ${newOnes(r.imported)}`;
  if (r.error === "limite") return `${name}: no admite más consultas hoy`;
  return `${name}: ${reason(r.error, name).charAt(0).toLowerCase()}${reason(r.error, name).slice(1)}`;
}

export type BankReturn = { code: string; state: string } | { error: true };

/** Al volver de reautorizar, la API redirige a /?eb_code=…&eb_state=… (o ?eb_error=1 si se canceló). */
export function readBankReturn(search: string): BankReturn | null {
  const q = new URLSearchParams(search);
  if (q.get("eb_error")) return { error: true };
  const code = q.get("eb_code");
  const state = q.get("eb_state");
  return code && state ? { code, state } : null;
}

export function reauthText(account: string, until: string): string {
  return `${accountLabel(account)} reautorizado · hasta ${day(until)} ${parse(until).getFullYear()}`;
}

/** «27 nov», para las hojas. */
export const shortDate = day;
