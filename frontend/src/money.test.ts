import { describe, expect, it } from "vitest";
import { amount, equalSplit, parseAmount, signedMoney, splitCalc, toApi } from "./money";

describe("amount", () => {
  it("una cifra del Inicio negativa lleva su −; positiva, sin signo", () => {
    expect(amount(-5000)).toBe("−50,00 €");
    expect(amount(123456)).toBe("1.234,56 €");
    expect(amount(0)).toBe("0,00 €");
  });
});

describe("parseAmount", () => {
  it("lee coma y punto como decimales", () => {
    expect(parseAmount("26,67")).toBe(2667);
    expect(parseAmount("26.67")).toBe(2667);
  });
  it("lee miles con punto y decimales con coma", () => {
    expect(parseAmount("1.234,56")).toBe(123456);
  });
  it("vacío es 0 y basura es NaN", () => {
    expect(parseAmount("  ")).toBe(0);
    expect(parseAmount("abc")).toBeNaN();
    expect(parseAmount("-5")).toBeNaN();
  });
  it("admite € y espacios", () => {
    expect(parseAmount(" 20 € ")).toBe(2000);
  });
});

describe("toApi", () => {
  it("céntimos a texto con punto", () => {
    expect(toApi(2667)).toBe("26.67");
    expect(toApi(5)).toBe("0.05");
  });
});

describe("equalSplit", () => {
  it("con tu parte, el céntimo que sobra es tuyo", () => {
    expect(equalSplit(8000, 2, true)).toEqual([2666, 2666]);
    expect(splitCalc(8000, [{ name: "Ana", cents: 2666 }, { name: "Juan", cents: 2666 }]).mine).toBe(2668);
  });
  it("cena de cuatro: 20 € cada uno", () => {
    expect(equalSplit(8000, 3, true)).toEqual([2000, 2000, 2000]);
  });
  it("sin ti, el resto va al primero", () => {
    expect(equalSplit(4000, 3, false)).toEqual([1334, 1333, 1333]);
  });
});

describe("splitCalc", () => {
  it("cuadra", () => {
    expect(splitCalc(8000, [{ name: "Juan", cents: 2000 }])).toEqual({ mine: 6000, error: null });
  });
  it("te pasas", () => {
    expect(splitCalc(8000, [{ name: "Juan", cents: 8500 }]).error).toBe(
      "Te pasas 5,00 €: la división suma 85,00 € y el movimiento es de 80,00 €",
    );
  });
  it("falta importe, no es número, repetida y sin nadie", () => {
    expect(splitCalc(8000, [{ name: "Juan", cents: 0 }]).error).toBe("Falta el importe de Juan");
    expect(splitCalc(8000, [{ name: "Juan", cents: NaN }]).error).toBe("El importe de Juan no es un número");
    expect(splitCalc(8000, [{ name: "Juan", cents: 10 }, { name: "Juan", cents: 10 }]).error).toBe("Juan está dos veces");
    expect(splitCalc(8000, []).error).toBe("Añade a alguien con + Persona");
  });
});

describe("signedMoney", () => {
  it("verde con +, rojo con − (U+2212), gris sin signo", () => {
    expect(signedMoney(2000, "pos")).toBe("+20,00 €");
    expect(signedMoney(-1500, "neg")).toBe("−15,00 €");
    expect(signedMoney(0, "muted")).toBe("0,00 €");
  });
});
