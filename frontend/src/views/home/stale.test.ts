import { describe, expect, it } from "vitest";
import { isStale } from "./HomeView";

describe("isStale: las cifras en pantalla son de otro periodo que el pedido", () => {
  it("sin datos o con otro periodo u otro día, sí", () => {
    expect(isStale({ period: "month" }, null)).toBe(true);
    expect(isStale({ period: "year" }, { period: "month" })).toBe(true);
    expect(isStale({ period: "month", day: "2026-10-31" }, { period: "month" })).toBe(true);
  });
  it("con lo mismo que se pidió, no", () => {
    expect(isStale({ period: "month" }, { period: "month" })).toBe(false);
    expect(isStale({ period: "week", day: "2026-11-02" }, { period: "week", day: "2026-11-02" })).toBe(false);
  });
});
