import { describe, expect, it } from "vitest";
import type { Bank } from "../../../types";
import { bankMessage, banksSummary, consentText, enableSheet, lastRunText, readBankReturn, reauthText, syncedText } from "./banks";

const TODAY = new Date(2026, 10, 27); // viernes 27 nov 2026

function bank(over: Partial<Bank> = {}): Bank {
  return {
    account: "imagin",
    sync_on: true,
    api_from: "2026-08-05",
    last_csv_day: "2026-08-04",
    consent_until: "2027-05-11",
    last_run: { date: "2026-11-27", ok: true, error: null, imported: 3 },
    failing_days: 0,
    synced_today: true,
    enable_from: null,
    enable_block: null,
    off_from: "2026-11-27",
    ...over,
  };
}

describe("lastRunText", () => {
  it("al día", () => {
    expect(lastRunText(bank(), TODAY)).toEqual({ text: "hoy · 3 nuevos", bad: false });
    expect(lastRunText(bank({ last_run: { date: "2026-11-26", ok: true, error: null, imported: 0 } }), TODAY)).toEqual({
      text: "ayer · nada nuevo",
      bad: false,
    });
    expect(lastRunText(bank({ last_run: { date: "2026-11-27", ok: true, error: null, imported: 1 } }), TODAY).text).toBe("hoy · 1 nuevo");
  });
  it("todavía no", () => {
    expect(lastRunText(bank({ last_run: null }), TODAY)).toEqual({ text: "todavía no", bad: false });
  });
  it("falló hoy", () => {
    const b = bank({ last_run: { date: "2026-11-27", ok: false, error: "limite", imported: 0 }, failing_days: 1 });
    expect(lastRunText(b, TODAY)).toEqual({ text: "falló hoy", bad: true });
  });
  it("falla 2 días", () => {
    const b = bank({ last_run: { date: "2026-11-27", ok: false, error: "limite", imported: 0 }, failing_days: 2 });
    expect(lastRunText(b, TODAY)).toEqual({ text: "falló ayer y hoy", bad: true });
    expect(lastRunText({ ...b, failing_days: 4 }, TODAY)).toEqual({ text: "falla desde el 24 nov", bad: true });
  });
  it("parado si el permiso caducó", () => {
    expect(lastRunText(bank({ consent_until: "2026-11-25" }), TODAY)).toEqual({ text: "parado", bad: true });
  });
});

describe("consentText", () => {
  it("lejos", () => expect(consentText(bank(), TODAY)).toEqual({ text: "hasta 11 may 2027", bad: false }));
  it("a 7 días o menos", () => {
    expect(consentText(bank({ consent_until: "2026-12-02" }), TODAY)).toEqual({ text: "caduca en 5 días", bad: true });
    expect(consentText(bank({ consent_until: "2026-11-28" }), TODAY)).toEqual({ text: "caduca mañana", bad: true });
    expect(consentText(bank({ consent_until: "2026-11-27" }), TODAY)).toEqual({ text: "caduca hoy", bad: true });
  });
  it("caducado", () => expect(consentText(bank({ consent_until: "2026-11-25" }), TODAY)).toEqual({ text: "caducó el 25 nov", bad: true }));
  it("sin permiso", () => expect(consentText(bank({ consent_until: null }), TODAY)).toEqual({ text: "sin permiso", bad: true }));
});

describe("bankMessage", () => {
  it("nada que decir si va bien", () => expect(bankMessage(bank(), TODAY)).toBeNull());
  it("falló hoy por el límite", () => {
    const b = bank({ last_run: { date: "2026-11-27", ok: false, error: "limite", imported: 0 }, failing_days: 1 });
    expect(bankMessage(b, TODAY)).toEqual({
      text: "Imagin ha dicho que hoy no admite más consultas. Mañana lo intento otra vez; si vuelve a fallar, lo verás aquí en rojo.",
      bad: false,
    });
  });
  it("falla 2 días", () => {
    const b = bank({ last_run: { date: "2026-11-27", ok: false, error: "limite", imported: 0 }, failing_days: 2 });
    expect(bankMessage(b, TODAY)).toEqual({
      text: "Falla desde ayer: Imagin ha dicho que hoy no admite más consultas. Si mañana sigue igual, prueba a reautorizar.",
      bad: true,
    });
  });
  it("hueco y páginas (revisión I1 e I2): la salida es el CSV", () => {
    const hueco = bank({ last_run: { date: "2026-11-27", ok: false, error: "hueco", imported: 0 }, failing_days: 1 });
    expect(bankMessage(hueco, TODAY)?.text).toBe(
      "El banco ya no llega hasta tu último movimiento: lo que falta solo puede venir por CSV. Apaga el sync y sube un CSV desde donde lo dejaste.",
    );
    expect(bankMessage(hueco, TODAY)?.bad).toBe(true);
    const pages = bank({ last_run: { date: "2026-11-27", ok: false, error: "paginas", imported: 0 }, failing_days: 1 });
    expect(bankMessage(pages, TODAY)?.text).toBe(
      "Hay más movimientos de los que Imagin deja pedir en un día. Apaga el sync y sube un CSV desde donde lo dejaste.",
    );
  });
  it("caduca pronto", () => {
    expect(bankMessage(bank({ consent_until: "2026-12-02" }), TODAY)).toEqual({
      text: "Cada 180 días el banco pide que lo confirmes otra vez. Si no, el sync se para el 2 dic.",
      bad: false,
    });
  });
  it("caducado", () => {
    expect(bankMessage(bank({ consent_until: "2026-11-25" }), TODAY)).toEqual({
      text: "El sync está parado. Reautoriza y traerá lo que falta.",
      bad: true,
    });
  });
});

describe("banksSummary", () => {
  it("Revolut primero", () => {
    const rv = bank({ account: "revolut" });
    const im = bank({ sync_on: false });
    expect(banksSummary([rv, im], TODAY)).toEqual({ text: "Revolut al día · Imagin por CSV", bad: false });
  });
  it("en rojo si algo falla", () => {
    const im = bank({ last_run: { date: "2026-11-27", ok: false, error: "limite", imported: 0 }, failing_days: 2 });
    expect(banksSummary([bank({ account: "revolut" }), im], TODAY)).toEqual({ text: "Revolut al día · Imagin falla desde ayer", bad: true });
    expect(banksSummary([bank({ consent_until: "2026-12-02" })], TODAY)).toEqual({ text: "Imagin: reautoriza en 5 días", bad: true });
    expect(banksSummary([bank({ consent_until: "2026-11-01" })], TODAY)).toEqual({ text: "Imagin: permiso caducado", bad: true });
  });
});

describe("enableSheet", () => {
  it("se puede", () => {
    expect(enableSheet(bank({ sync_on: false, enable_from: "2026-11-27", last_csv_day: "2026-11-26" }), TODAY)).toEqual({
      kind: "ok",
      from: "27 nov",
      csvUntil: "26 nov",
    });
  });
  it("hueco", () => {
    const b = bank({ sync_on: false, enable_block: { code: "hueco", desde: "2026-08-30", falta_desde: "2026-08-05", ultimo: "2026-08-04" } });
    expect(enableSheet(b, TODAY)).toEqual({ kind: "hueco", desde: "30 ago", faltaDesde: "5 ago", faltaHasta: "29 ago", ultimo: "4 ago" });
  });
  it("otros motivos", () => {
    expect(enableSheet(bank({ sync_on: false, enable_block: { code: "csv_hoy", ultimo: "2026-11-27" } }), TODAY).kind).toBe("csv_hoy");
    expect(enableSheet(bank({ sync_on: false, enable_block: { code: "sin_permiso" } }), TODAY).kind).toBe("sin_permiso");
  });
});

describe("vuelta del banco", () => {
  it("lee el código de la URL", () => {
    expect(readBankReturn("?eb_code=c1&eb_state=revolut.1.x")).toEqual({ code: "c1", state: "revolut.1.x" });
    expect(readBankReturn("?eb_error=1")).toEqual({ error: true });
    expect(readBankReturn("")).toBeNull();
    expect(readBankReturn("?otra=1")).toBeNull();
  });
  it("píldora al volver", () => {
    expect(reauthText("imagin", "2027-05-26")).toBe("Imagin reautorizado · hasta 26 may 2027");
  });
});

describe("syncedText", () => {
  it("píldora tras sincronizar", () => {
    expect(syncedText("imagin", { ok: true, error: null, imported: 3, pending: 2 })).toBe("Imagin · 3 nuevos");
    expect(syncedText("imagin", { ok: true, error: null, imported: 0, pending: 0 })).toBe("Imagin · nada nuevo");
    expect(syncedText("imagin", { ok: false, error: "limite", imported: 0, pending: 0 })).toBe("Imagin: no admite más consultas hoy");
  });
});
