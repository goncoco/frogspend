import { describe, expect, it } from "vitest";
import { accountLine, bankOf, lastDay } from "./importing";

const today = new Date(2026, 10, 13);

describe("accountLine", () => {
  it("cada cuenta hasta su último movimiento, la más reciente primero", () => {
    expect(
      accountLine(
        [
          { name: "imagin", last_booked_at: "2026-08-04" },
          { name: "revolut", last_booked_at: "2026-11-12" },
        ],
        today,
      ),
    ).toBe("Revolut hasta 12 nov · Imagin hasta 4 ago");
  });

  it("una cuenta vacía lo dice", () => {
    expect(accountLine([{ name: "imagin", last_booked_at: null }], today)).toBe("Imagin sin movimientos");
  });
});

describe("lastDay", () => {
  it("con el año si no es el actual", () => {
    expect(lastDay("2026-08-04", today)).toBe("4 ago");
    expect(lastDay("2025-12-30", today)).toBe("30 dic 2025");
  });
});

describe("bankOf", () => {
  it("el banco a partir del origen del import", () => {
    expect(bankOf("csv_revolut")).toBe("Revolut");
    expect(bankOf("csv_imagin")).toBe("Imagin");
  });
});
