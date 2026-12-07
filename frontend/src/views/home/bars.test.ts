import { describe, expect, it } from "vitest";
import { barWidths } from "./CategoryBars";
import { niceStep } from "./MonthChart";

const row = (name: string, normal: string, exceptional: string) => ({
  id: name,
  name,
  color: "gris",
  icon: "otros",
  normal,
  exceptional,
  total: (Number(normal) + Number(exceptional)).toFixed(2),
});

describe("barWidths", () => {
  it("la mayor llena la barra y lo excepcional es proporcional", () => {
    expect(barWidths([row("Piso", "100.00", "300.00"), row("Super", "200.00", "0.00")])).toEqual([
      { normal: 25, exceptional: 75 },
      { normal: 50, exceptional: 0 },
    ]);
  });
  it("una categoría en negativo no tiene barra", () => {
    expect(barWidths([row("Super", "50.00", "0.00"), row("Compras", "-24.00", "0.00")])).toEqual([
      { normal: 100, exceptional: 0 },
      { normal: 0, exceptional: 0 },
    ]);
  });
});

describe("niceStep (céntimos)", () => {
  it("el primer paso redondo que deja cuatro líneas o menos", () => {
    expect(niceStep(9000)).toBe(10000);
    expect(niceStep(190000)).toBe(50000);
    expect(niceStep(210000)).toBe(100000);
    expect(niceStep(0)).toBe(10000);
  });
});
