import { describe, expect, test } from "vitest";
import { chronological, createInflight, initial, position, reduce, type State } from "./session";
import type { Tx } from "./types";

const tx = (id: string): Tx => ({
  id, account: "imagin", booked_at: "2026-11-10", booked_time: null, paid_on: null, amount_eur: "-1.00",
  description_raw: id, concept: id, title: id, counterparty: null, type: "expense", transfer_group: null, hint: null, person_like: false, person_hint: null,
});
const ids = (s: State) => s.queue.map((t) => t.id);
const loaded = () => reduce(initial, { kind: "load", txs: [tx("a"), tx("b"), tx("c")] });

describe("sesión de clasificar", () => {
  test("load pone la cola y el total", () => {
    const s = loaded();
    expect(ids(s)).toEqual(["a", "b", "c"]);
    expect(s.total).toBe(3);
    expect(position(s)).toBe(1);
  });

  test("applied quita el frente y avanza la posición", () => {
    const s = reduce(loaded(), { kind: "applied", id: "a", label: "Super" });
    expect(ids(s)).toEqual(["b", "c"]);
    expect(s.done.map((d) => [d.tx.id, d.label])).toEqual([["a", "Super"]]);
    expect(position(s)).toBe(2);
  });

  test("applied sobre otro id no hace nada (doble toque)", () => {
    const s0 = reduce(loaded(), { kind: "applied", id: "a", label: "Super" });
    const s1 = reduce(s0, { kind: "applied", id: "a", label: "Ocio" });
    expect(s1).toBe(s0);
  });

  test("saltar manda al final", () => {
    expect(ids(reduce(loaded(), { kind: "skip" }))).toEqual(["b", "c", "a"]);
  });

  test("fallo vuelve al frente y sale de done", () => {
    const s0 = reduce(loaded(), { kind: "applied", id: "a", label: "Super" });
    const s1 = reduce(s0, { kind: "failed", id: "a" });
    expect(ids(s1)).toEqual(["a", "b", "c"]);
    expect(s1.done).toEqual([]);
  });

  test("deshacer vuelve al frente el último hecho", () => {
    let s = reduce(loaded(), { kind: "applied", id: "a", label: "Super" });
    s = reduce(s, { kind: "applied", id: "b", label: "Ocio" });
    s = reduce(s, { kind: "undone" });
    expect(ids(s)).toEqual(["b", "c"]);
    expect(s.done.map((d) => d.tx.id)).toEqual(["a"]);
    s = reduce(s, { kind: "undone" });
    expect(ids(s)).toEqual(["a", "b", "c"]);
  });

  test("deshacer sin nada hecho no cambia nada", () => {
    const s = loaded();
    expect(reduce(s, { kind: "undone" })).toBe(s);
  });

  test("jump sigue desde ese: después viene el siguiente en fecha y los anteriores van al final", () => {
    const four = reduce(initial, { kind: "load", txs: [tx("a"), tx("b"), tx("c"), tx("d")] });
    const s = reduce(four, { kind: "jump", id: "b" });
    expect(ids(s)).toEqual(["b", "c", "d", "a"]);
    expect(ids(reduce(s, { kind: "applied", id: "b", label: "Super" }))).toEqual(["c", "d", "a"]);
  });

  test("la lista siempre va en orden cronológico, aunque se salte o se elija uno", () => {
    const four = reduce(initial, { kind: "load", txs: [tx("a"), tx("b"), tx("c"), tx("d")] });
    let s = reduce(four, { kind: "jump", id: "c" });
    expect(chronological(s).map((t) => t.id)).toEqual(["a", "b", "c", "d"]);
    s = reduce(s, { kind: "skip" });
    expect(chronological(s).map((t) => t.id)).toEqual(["a", "b", "c", "d"]);
    s = reduce(s, { kind: "applied", id: "d", label: "Super" });
    s = reduce(s, { kind: "undone" });
    expect(chronological(s).map((t) => t.id)).toEqual(["a", "b", "c", "d"]);
  });

  test("removed quita varios (regla aplicada) y descuenta del total", () => {
    const s = reduce(loaded(), { kind: "removed", ids: ["b", "c"] });
    expect(ids(s)).toEqual(["a"]);
    expect(s.total).toBe(1);
  });
});

describe("peticiones en vuelo", () => {
  test("un doble toque solo envía una clasificación", async () => {
    const inflight = createInflight();
    let calls = 0;
    let release!: () => void;
    const send = () => {
      calls += 1;
      return new Promise<void>((r) => (release = r));
    };
    expect(inflight.start("a", send)).toBe(true);
    expect(inflight.start("a", send)).toBe(false);
    expect(calls).toBe(1);
    release();
    await inflight.wait("a");
    expect(inflight.start("a", send)).toBe(true);
    expect(calls).toBe(2);
  });

  test("wait de un id sin petición resuelve al momento", async () => {
    await expect(createInflight().wait("x")).resolves.toBeUndefined();
  });
});
