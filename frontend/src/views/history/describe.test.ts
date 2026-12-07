import { describe, expect, it } from "vitest";
import type { TxEvent, TxState } from "../../types";
import { describeState, originText, queryFromHome, reloadSize, rowDate, stamp, toCardTx, eventWho, stateIcon } from "./describe";
import type { TxDetailTx } from "../../types";

describe("toCardTx", () => {
  it("la tarjeta de Clasificar con el movimiento de la ficha, sin pista", () => {
    const d: TxDetailTx = {
      id: "t1", booked_at: "2026-11-08", booked_time: null, paid_on: null, account: "imagin", amount_eur: "20.00",
      description_raw: "BIZUM DE JUAN", concept: "BIZUM DE JUAN", title: "Bizum de Juan", counterparty: "Juan García",
      state: { status: "classified", type: "income", category_id: null, category: null, category_look: null, is_exceptional: false, is_refund: false, persons: [] },
      mine: "0.00", origin: { actor: "user", rule_id: null, rule_value: null },
      status: "classified", type: "income", person_like: true, person_hint: "p2", transfer_group: null,
    };
    const tx = toCardTx(d);
    expect(tx).toMatchObject({ id: "t1", account: "imagin", amount_eur: "20.00", person_like: true, person_hint: "p2", type: "income", hint: null });
  });
});

describe("reloadSize", () => {
  it("al volver de una ficha recarga lo que había, entre 50 y 200", () => {
    expect(reloadSize(0)).toBe(50);
    expect(reloadSize(120)).toBe(120);
    expect(reloadSize(450)).toBe(200);
  });
});

describe("rowDate", () => {
  it("fecha corta, con el año solo si no es el actual", () => {
    const today = new Date(2026, 10, 13);
    expect(rowDate("2026-11-08", today)).toBe("dom 8 nov");
    expect(rowDate("2025-12-20", today)).toBe("20 dic 2025");
  });
});

const state = (over: Partial<TxState>): TxState => ({
  status: "classified",
  type: "expense",
  category_id: "c",
  category: "Super",
  category_look: { color: "verde", icon: "super" },
  is_exceptional: false,
  is_refund: false,
  persons: [],
  ...over,
});
const juan = { id: "p2", name: "Juan", kind: "person_payment" as const, amount: "20.00" };

describe("describeState", () => {
  it("pendiente y Movimiento", () => {
    expect(describeState(state({ status: "pending", category: null, category_id: null }), false)).toBe("Pendiente");
    expect(describeState(state({ type: "transfer", category: null, category_id: null }), false)).toBe("Movimiento");
  });

  it("un pago de o a una persona", () => {
    const bizum = state({ type: "income", category: null, category_id: null, persons: [juan] });
    expect(describeState(bizum, true)).toBe("Te pagó Juan");
    expect(describeState({ ...bizum, type: "expense" }, false)).toBe("Pago a Juan");
  });

  it("devolución, división y excepcional", () => {
    expect(describeState(state({ type: "income", is_refund: true, category: "Compras" }), true)).toBe("Devolución · Compras");
    const dinner = state({
      category: "Comer fuera",
      persons: [
        { id: "p1", name: "Ana", kind: "invited", amount: "20.00" },
        { ...juan, kind: "owed" },
      ],
    });
    expect(describeState(dinner, false)).toBe("Comer fuera · con Ana y Juan");
    expect(describeState(state({ is_exceptional: true }), false)).toBe("Super · excepcional");
  });
});

describe("originText", () => {
  it("tú o la regla", () => {
    expect(originText({ actor: "user", rule_id: null, rule_value: null })).toBe("tú");
    expect(originText({ actor: "rule", rule_id: "r", rule_value: "MERCADONA" })).toBe("regla «MERCADONA»");
  });
});

describe("stamp", () => {
  const today = new Date("2026-11-13T12:00:00+01:00");
  it("día y hora de Madrid", () => {
    expect(stamp("2026-11-08T18:03:00+00:00", today)).toBe("dom 8 nov, 19:03");
    expect(stamp("2026-11-13T09:30:00+01:00", today)).toBe("hoy, 09:30");
    expect(stamp("2026-11-12T23:30:00+00:00", today)).toBe("hoy, 00:30");
    expect(stamp("2026-11-12T10:00:00+01:00", today)).toBe("ayer, 10:00");
    expect(stamp("2025-12-20T10:00:00+01:00", today)).toBe("sáb 20 dic 2025, 10:00");
  });
});

describe("queryFromHome", () => {
  it("un mes elegido en Año abre ese mes, con la categoría por su id", () => {
    expect(queryFromHome({ category: "c-super", period: "month", from: "2026-10-01", to: "2026-10-31", label: "octubre 2026" })).toEqual({
      period: "month",
      day: "2026-10-01",
      category: "c-super",
    });
  });
  it("Total abre todo", () => {
    expect(queryFromHome({ category: "c-super", period: "total", from: "2025-01-01", to: "2026-11-13", label: "todo" })).toEqual({
      period: "all",
      category: "c-super",
    });
  });
});

describe("eventWho", () => {
  const ev = (over: Partial<TxEvent>): TxEvent => ({
    id: 1, at: "2026-11-13T19:03:00+00:00", kind: "user", reason: null, reason_category: null, rule_value: null, file_name: null, before: null,
    after: { status: "classified", type: "expense", category_id: "c", category: "Ocio", category_look: { color: "rosa", icon: "ocio" }, is_exceptional: false, is_refund: false, persons: [] },
    ...over,
  });
  it("quién y por qué", () => {
    expect(eventWho(ev({}))).toBe("Tú");
    expect(eventWho(ev({ kind: "rule", rule_value: "DECATHLON" }))).toBe("Regla «DECATHLON»");
    expect(eventWho(ev({ kind: "rule", rule_value: "DECATHLON", reason: "reapply" }))).toBe("Regla «DECATHLON», reaplicada");
    expect(eventWho(ev({ kind: "undo", reason: "undo_bulk" }))).toBe("Deshecho en bloque");
    expect(eventWho(ev({ reason: "deactivate", reason_category: "Suscripciones" }))).toBe("Tú, al desactivar Suscripciones");
  });
});

describe("stateIcon", () => {
  it("pinta con el color y el icono elegidos, no con el nombre", () => {
    expect(stateIcon({ state: state({ category: "Supermercado", category_look: { color: "violeta", icon: "huella" } }) })).toEqual({ icon: "huella", color: "violeta" });
  });
  it("una devolución lleva la flecha de vuelta en el color de su categoría", () => {
    expect(stateIcon({ state: state({ is_refund: true }) })).toEqual({ icon: "devolucion", color: "verde" });
  });
  it("Movimiento y los pagos a personas tienen su propio aspecto", () => {
    expect(stateIcon({ state: state({ type: "transfer", category: null, category_look: null }) })).toEqual({ icon: "movimiento", color: "movimiento" });
    expect(stateIcon({ state: state({ category_id: null, category: null, category_look: null }) })).toEqual({ icon: "t-personas", color: "gris" });
  });
});
