import { describe, expect, it } from "vitest";
import { compareLabel, diffShort, diffText, pendingWhere, periodLabel, periodName, previousName, shiftDay } from "./period";

describe("rango de un solo día", () => {
  it("«2 nov», no «2–2 nov»", () => {
    expect(periodLabel("week", "2026-11-02", "2026-11-02")).toBe("2 nov");
    expect(compareLabel("week", "2026-11-02", "2026-11-02")).toBe("Comparado con 2 nov");
    expect(compareLabel("month", "2026-10-01", "2026-10-01")).toBe("Comparado con 1 oct");
  });
});

describe("periodLabel (selector en una fila)", () => {
  it("semana dentro de un mes, cruzando de mes y de año", () => {
    expect(periodLabel("week", "2026-11-09", "2026-11-15")).toBe("9–15 nov");
    expect(periodLabel("week", "2026-10-27", "2026-11-02")).toBe("27 oct – 2 nov");
    expect(periodLabel("week", "2026-12-28", "2027-01-03")).toBe("28 dic – 3 ene");
  });
  it("mes, año y total", () => {
    expect(periodLabel("month", "2026-11-01", "2026-11-30")).toBe("nov 26");
    expect(periodLabel("year", "2026-01-01", "2026-12-31")).toBe("2026");
    expect(periodLabel("total", "2025-01-02", "2026-11-13")).toBe("ene 25 – hoy");
  });
});

describe("periodName (filtro del Historial)", () => {
  it("nombre largo", () => {
    expect(periodName("week", "2026-11-09", "2026-11-15")).toBe("9–15 nov");
    expect(periodName("month", "2026-11-01", "2026-11-30")).toBe("noviembre 2026");
    expect(periodName("year", "2026-01-01", "2026-12-31")).toBe("2026");
    expect(periodName("total", "2025-01-02", "2026-11-13")).toBe("todo");
  });
});

describe("compareLabel", () => {
  it("semana", () => {
    expect(compareLabel("week", "2026-11-02", "2026-11-06")).toBe("Comparado con 2–6 nov");
  });
  it("mes entero o recortado", () => {
    expect(compareLabel("month", "2026-10-01", "2026-10-31")).toBe("Comparado con octubre");
    expect(compareLabel("month", "2026-10-01", "2026-10-13")).toBe("Comparado con 1–13 oct");
    expect(compareLabel("month", "2026-11-01", "2026-11-30")).toBe("Comparado con noviembre");
  });
  it("año entero o recortado", () => {
    expect(compareLabel("year", "2025-01-01", "2025-12-31")).toBe("Comparado con 2025");
    expect(compareLabel("year", "2025-01-01", "2025-11-13")).toBe("Comparado con 1 ene – 13 nov 2025");
  });
});

describe("previousName y pendingWhere", () => {
  it("nombre del periodo anterior", () => {
    expect(previousName("week", "2026-11-02")).toBe("La semana anterior");
    expect(previousName("month", "2026-10-01")).toBe("Octubre");
    expect(previousName("year", "2025-01-01")).toBe("2025");
  });
  it("dónde están los pendientes", () => {
    expect(pendingWhere("week", "2026-11-09", true)).toBe("esta semana");
    expect(pendingWhere("week", "2026-11-02", false)).toBe("esa semana");
    expect(pendingWhere("month", "2026-11-01", true)).toBe("en noviembre");
    expect(pendingWhere("year", "2026-01-01", true)).toBe("en 2026");
    expect(pendingWhere("total", "2025-01-02", true)).toBe("en total");
  });
});

describe("textos de comparación (céntimos)", () => {
  it("diffText", () => {
    expect(diffText(114720, 124010, true)).toBe("92,90 € menos (−7 %)");
    expect(diffText(15588, 0, true)).toBe("155,88 € más");
    expect(diffText(-10869, -26457, false)).toBe("155,88 € más");
    expect(diffText(500, 500, true)).toBe("igual");
  });
  it("diffShort", () => {
    expect(diffShort(215000, 0)).toBe("+2.150,00 €");
    expect(diffShort(13893, 19286)).toBe("−53,93 €");
    expect(diffShort(1, 1)).toBe("igual");
  });
});

describe("shiftDay", () => {
  it("un día antes del inicio o después del final", () => {
    expect(shiftDay("2026-11-01", "2026-11-30", -1)).toBe("2026-10-31");
    expect(shiftDay("2026-12-28", "2027-01-03", 1)).toBe("2027-01-04");
    expect(shiftDay("2026-03-01", "2026-03-31", -1)).toBe("2026-02-28");
  });
});
