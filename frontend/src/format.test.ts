import { describe, expect, test } from "vitest";
import { accountLabel, dayLine, eur, longDay, paidDay, route } from "./format";
import type { Tx } from "./types";

describe("eur", () => {
  test("gasto con menos tipográfico", () => expect(eur("-80.00")).toBe("−80,00 €"));
  test("ingreso con más", () => expect(eur("20")).toBe("+20,00 €"));
  test("agrupa miles también con cuatro cifras", () => expect(eur("-1234.56")).toBe("−1.234,56 €"));
  test("millones", () => expect(eur(1234567.8)).toBe("+1.234.567,80 €"));
});

describe("dayLine", () => {
  const today = new Date(2026, 10, 12, 9, 0); // jueves 12 nov 2026
  test("con hora y antigüedad", () =>
    expect(dayLine("2026-11-10", "21:47:00", today)).toBe("martes 10 nov · hace 2 días · 21:47"));
  test("ayer sin hora", () => expect(dayLine("2026-11-11", null, today)).toBe("miércoles 11 nov · ayer"));
  test("hoy", () => expect(dayLine("2026-11-12", null, today)).toBe("jueves 12 nov · hoy"));
  test("otro año lo dice", () => expect(dayLine("2025-12-31", null, today)).toBe("miércoles 31 dic 2025 · hace 316 días"));
});

test("accountLabel pone mayúscula", () => {
  expect(accountLabel("imagin")).toBe("Imagin");
  expect(accountLabel("revolut")).toBe("Revolut");
});

describe("route", () => {
  const base: Tx = {
    id: "1", account: "imagin", booked_at: "2026-11-10", booked_time: null, paid_on: null, amount_eur: "-34.27",
    description_raw: "COMPRA TARJ. MERCADONA", concept: "MERCADONA", title: "MERCADONA", counterparty: null,
    type: "expense", transfer_group: null, hint: null, person_like: false, person_hint: null,
  };
  test("gasto: tú pagas", () => expect(route(base)).toBe("Tú → MERCADONA"));
  test("ingreso: te pagan", () =>
    expect(route({ ...base, amount_eur: "20.00", type: "income", counterparty: "Ana Garcia" })).toBe("Ana Garcia → Tú"));
  test("sin título usa el concepto", () => expect(route({ ...base, title: null })).toBe("Tú → COMPRA TARJ. MERCADONA"));
});

describe("longDay", () => {
  test("día de la semana, día y mes", () => expect(longDay(new Date(2026, 10, 13))).toBe("viernes 13 nov"));
});

describe("paidDay", () => {
  test("enseña cuándo pagaste si el banco lo da, y si no, la fecha del cargo", () => {
    expect(paidDay({ booked_at: "2026-01-01", paid_on: "2025-12-31" })).toBe("2025-12-31");
    expect(paidDay({ booked_at: "2026-01-01", paid_on: null })).toBe("2026-01-01");
  });
});
