import { describe, expect, it } from "vitest";
import { nearestSlot } from "./MonthChart";

describe("nearestSlot", () => {
  it("la columna más cercana al dedo, sin salirse de los extremos", () => {
    expect(nearestSlot(0, 34, 14, 23)).toBe(0);
    expect(nearestSlot(34 + 14 * 5 + 1, 34, 14, 23)).toBe(5);
    expect(nearestSlot(400, 34, 14, 23)).toBe(22);
  });
});
