import { describe, expect, it } from "vitest";
import type { Category, TxState } from "../../types";
import { categoryBody, isUnchanged, keepAllocations, personBody, pickLabel, refundBlocked, splitBlocked } from "./body";
import type { Target } from "./parts";

const cat = (id: string, name: string, kind: "expense" | "income" = "expense"): Category => ({ id, key: id, name, kind, position: 0, color: "gris", icon: "otros" });
const super_: Target = { kind: "category", category: cat("c-super", "Super") };
const comer: Target = { kind: "category", category: cat("c-comer", "Comer fuera") };

const dinner: TxState = {
  status: "classified",
  type: "expense",
  category_id: "c-comer",
  category: "Comer fuera",
  category_look: { color: "naranja", icon: "comer-fuera" },
  is_exceptional: false,
  is_refund: false,
  persons: [
    { id: "p-ana", name: "Ana", kind: "invited", amount: "20.00" },
    { id: "p-juan", name: "Juan", kind: "owed", amount: "20.00" },
  ],
};

const base = { income: false, exceptional: false, refund: false, rule: null, keep: [] };

describe("categoryBody", () => {
  it("gasto normal sin personas", () => {
    expect(categoryBody({ ...base, target: super_, exceptional: true })).toEqual({
      type: "expense",
      category_id: "c-super",
      is_exceptional: true,
      is_refund: false,
    });
  });

  it("conserva la división que se le pasa", () => {
    const keep = keepAllocations(dinner);
    expect(categoryBody({ ...base, target: comer, keep }).allocations).toEqual(keep);
  });

  it("con regla: solo dice si va con importe, el concepto lo pone la API", () => {
    const body = categoryBody({ ...base, target: super_, rule: { withAmount: true } });
    expect(body.rule).toEqual({ with_amount: true });
    expect(body).not.toHaveProperty("rule_value");
    expect(categoryBody({ ...base, target: super_, rule: { withAmount: false } }).rule).toEqual({ with_amount: false });
    expect(categoryBody({ ...base, target: super_ })).not.toHaveProperty("rule");
  });

  it("devolución en un ingreso", () => {
    const body = categoryBody({ ...base, income: true, refund: true, exceptional: true, target: super_ });
    expect(body).toMatchObject({ type: "income", is_refund: true, is_exceptional: false });
  });

  it("Movimiento", () => {
    expect(categoryBody({ ...base, target: { kind: "transfer" } })).toEqual({
      type: "transfer",
      category_id: null,
      is_exceptional: false,
      is_refund: false,
    });
  });
});

describe("personBody", () => {
  it("el importe entero a una persona", () => {
    expect(personBody(true, { id: "p-juan", name: "Juan" }, "20.00")).toEqual({
      type: "income",
      category_id: null,
      is_exceptional: false,
      is_refund: false,
      allocations: [{ kind: "person_payment", amount: "20.00", person_id: "p-juan" }],
    });
    expect(personBody(false, { id: null, name: "Pablo" }, "5.00").allocations).toEqual([
      { kind: "person_payment", amount: "5.00", person_name: "Pablo" },
    ]);
  });
});

describe("keepAllocations", () => {
  it("un pago a una persona no es una división", () => {
    const bizum: TxState = { ...dinner, category_id: null, category: null, type: "income",
      persons: [{ id: "p-juan", name: "Juan", kind: "person_payment", amount: "20.00" }] };
    expect(keepAllocations(bizum)).toEqual([]);
  });

  it("la cena conserva sus dos personas", () => {
    expect(keepAllocations(dinner)).toEqual([
      { kind: "invited", amount: "20.00", person_id: "p-ana" },
      { kind: "owed", amount: "20.00", person_id: "p-juan" },
    ]);
  });
});

describe("isUnchanged", () => {
  it("las mismas personas en otro orden no es un cambio", () => {
    const body = categoryBody({ ...base, target: comer, keep: [...keepAllocations(dinner)].reverse() });
    expect(isUnchanged(dinner, body)).toBe(true);
  });

  it("cambiar solo Excepcional sí lo es", () => {
    const body = categoryBody({ ...base, target: comer, exceptional: true, keep: keepAllocations(dinner) });
    expect(isUnchanged(dinner, body)).toBe(false);
  });

  it("crear una regla sobre la misma categoría sí es un cambio", () => {
    const super_state: TxState = { ...dinner, category_id: "c-super", category: "Super", persons: [] };
    expect(isUnchanged(super_state, categoryBody({ ...base, target: super_, rule: { withAmount: false } }))).toBe(false);
  });

  it("de pendiente a cualquier cosa es un cambio", () => {
    const pending: TxState = { ...dinner, status: "pending", category_id: null, category: null, persons: [] };
    expect(isUnchanged(pending, categoryBody({ ...base, target: { kind: "transfer" } }))).toBe(false);
  });
});

describe("splitBlocked", () => {
  it("una regla o una devolución no se reparten", () => {
    expect(splitBlocked(true, false)).toBe("Una regla no puede repartir con personas");
    expect(splitBlocked(false, true)).toBe("Una devolución no se reparte con personas");
    expect(splitBlocked(false, false)).toBeNull();
  });
});

describe("pickLabel", () => {
  it("dice lo mismo que la píldora de siempre", () => {
    expect(pickLabel(comer, categoryBody({ ...base, target: comer, exceptional: true }), "")).toBe("Comer fuera · excepcional");
    expect(pickLabel(super_, categoryBody({ ...base, target: super_, rule: { withAmount: false } }), "34,27 €")).toBe("Super · regla creada");
    expect(pickLabel(super_, categoryBody({ ...base, target: super_, rule: { withAmount: true } }), "2,99 €")).toBe(
      "Super · regla creada, solo 2,99 €",
    );
    const refund = categoryBody({ ...base, income: true, refund: true, target: super_ });
    expect(pickLabel(super_, refund, "")).toBe("Super · devolución");
  });
});

describe("refundBlocked", () => {
  it("un ingreso repartido con personas no puede ser devolución", () => {
    expect(refundBlocked(0)).toBeNull();
    expect(refundBlocked(2)).toBe("quita antes el reparto en Dividir");
  });
});
