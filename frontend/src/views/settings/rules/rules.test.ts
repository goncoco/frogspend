import { describe, expect, it } from "vitest";
import type { ReapplyPreview, Rule } from "../../../types";
import { fromApiAmount, reapplyBreakdown, reapplyNotes, reapplyTitle, ruleLine, toApiAmount, undoText } from "./rules";

const rule = (over: Partial<Rule> = {}): Rule => ({
  id: "r1",
  concept: "MERCADONA STA. M",
  exact: true,
  amount: null,
  category_id: "c-super",
  category: "Super",
  category_look: { color: "verde", icon: "super" },
  active: true,
  count: 4,
  ...over,
});

const preview: ReapplyPreview = {
  by_rule: 3,
  by_category: [{ category: "Compras", count: 3 }],
  manual: [
    { id: "a", booked_at: "2026-04-18", category: "Regalos", split: false },
    { id: "b", booked_at: "2026-09-05", category: "Compras", split: true },
  ],
  never: 1,
  same: 1,
  other: 0,
  other_sign: 0,
  kind: "expense",
};

describe("ruleLine", () => {
  it("categoría y movimientos, con importe si lo lleva", () => {
    expect(ruleLine(rule())).toBe("→ Super · 4 movimientos");
    expect(ruleLine(rule({ category: "Suscripciones", amount: "2.99", count: 1 }))).toBe("→ Suscripciones · solo 2,99 € · 1 movimiento");
    expect(ruleLine(rule({ count: 0 }))).toBe("→ Super · 0 movimientos");
  });
});

describe("reapplyTitle", () => {
  it("cuenta lo de la regla y, con el interruptor, lo puesto a mano", () => {
    expect(reapplyTitle(preview, false, "Ocio")).toBe("Cambiarían 3 a Ocio");
    expect(reapplyTitle(preview, true, "Ocio")).toBe("Cambiarían 5 a Ocio");
    expect(reapplyTitle({ ...preview, by_rule: 0, manual: [] }, true, "Ocio")).toBe("No cambiaría ninguno");
    expect(reapplyTitle({ ...preview, by_rule: 1, manual: [] }, false, "Ocio")).toBe("Cambiaría 1 a Ocio");
  });
});

describe("reapplyBreakdown", () => {
  it("de qué categorías salen", () => {
    expect(reapplyBreakdown(preview, false)).toBe("3 de Compras. Si están divididos o son excepcionales, siguen igual: solo cambia la categoría.");
    expect(reapplyBreakdown(preview, true)).toBe(
      "4 de Compras, 1 de Regalos. Si están divididos o son excepcionales, siguen igual: solo cambia la categoría.",
    );
    expect(reapplyBreakdown({ ...preview, by_rule: 0, by_category: [], manual: [] }, true)).toBe("");
  });
});

describe("reapplyNotes", () => {
  it("lo que no se toca", () => {
    expect(reapplyNotes(preview, "Ocio")).toBe("Nunca se tocan: 1 devolución, Movimiento o pago a persona. Ya están en Ocio: 1.");
    expect(reapplyNotes({ ...preview, never: 2, same: 0, other: 3 }, "Ocio")).toBe(
      "Nunca se tocan: 2 devoluciones, Movimientos o pagos a personas. 3 los gana otra regla con importe.",
    );
    expect(reapplyNotes({ ...preview, never: 0, same: 0, other: 1 }, "Ocio")).toBe("1 lo gana otra regla con importe.");
    expect(reapplyNotes({ ...preview, never: 0, same: 0 }, "Ocio")).toBe("");
  });
  it("lo de signo contrario va aparte, no como devolución", () => {
    expect(reapplyNotes({ ...preview, never: 1, same: 0, other_sign: 2 }, "Ocio")).toBe(
      "Nunca se tocan: 1 devolución, Movimiento o pago a persona. 2 son ingresos.",
    );
    expect(reapplyNotes({ ...preview, never: 0, same: 0, other_sign: 1 }, "Ocio")).toBe("1 es un ingreso.");
    expect(reapplyNotes({ ...preview, never: 0, same: 0, other_sign: 2, kind: "income" }, "Nómina")).toBe("2 son gastos.");
  });
});

describe("undoText", () => {
  it("dice si alguno se quedó como estaba", () => {
    expect(undoText(3, 0)).toBe("Deshecho en bloque");
    expect(undoText(2, 1)).toBe("Deshecho en bloque · 1 no, lo cambiaste después");
    expect(undoText(1, 2)).toBe("Deshecho en bloque · 2 no, los cambiaste después");
  });
});

describe("importe de la hoja", () => {
  it("de lo que escribes a la API y de vuelta", () => {
    expect(toApiAmount("2,99")).toBe("2.99");
    expect(toApiAmount("2.99")).toBe("2.99");
    expect(toApiAmount("1.234,50")).toBe("1234.50");
    expect(toApiAmount(" 12 ")).toBe("12.00");
    expect(toApiAmount("")).toBeNull();
    expect(toApiAmount("abc")).toBeNull();
    expect(toApiAmount("0")).toBeNull();
    expect(fromApiAmount("2.99")).toBe("2,99");
    expect(fromApiAmount("1234.50")).toBe("1234,50");
  });
});
