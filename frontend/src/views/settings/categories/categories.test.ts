import { describe, expect, it } from "vitest";
import { destNote, destQuestion, sameColor, saveMessage, usageLine } from "./categories";

const u = (movements: number, rules: number, entries: number) => ({ movements, rules, entries });

describe("usageLine", () => {
  it("en la lista, abreviado para que quepa", () => {
    expect(usageLine(u(36, 1, 2), true)).toBe("36 movimientos · 1 regla · 2 de Personas");
  });
  it("en la hoja, entero", () => {
    expect(usageLine(u(1, 2, 1), false)).toBe("1 movimiento · 2 reglas · 1 apunte de Personas");
  });
  it("sin uso", () => {
    expect(usageLine(u(0, 0, 0), true)).toBe("Sin usar");
    expect(usageLine(u(0, 0, 0), false)).toBe("Sin movimientos, reglas ni apuntes");
  });
});

describe("destQuestion", () => {
  it("nombra movimientos y apuntes", () => {
    expect(destQuestion(u(36, 1, 2))).toBe("¿A dónde pasan sus 36 movimientos y 2 apuntes de Personas?");
  });
  it("en singular si es uno solo", () => {
    expect(destQuestion(u(1, 0, 0))).toBe("¿A dónde pasa su movimiento?");
  });
  it("si solo tiene reglas, pregunta por ellas", () => {
    expect(destQuestion(u(0, 2, 0))).toBe("¿A dónde pasan sus 2 reglas?");
  });
});

describe("destNote", () => {
  it("explica lo que pasa con lo demás", () => {
    expect(destNote(u(24, 2, 0))).toBe(
      "Sus 2 reglas pasan también ahí. Si están divididos o son excepcionales, siguen igual: solo cambia la categoría.",
    );
    expect(destNote(u(36, 1, 2))).toBe(
      "Su regla pasa también ahí. Los apuntes se mueven con su fecha: ningún saldo cambia. Si están divididos o son excepcionales, siguen igual: solo cambia la categoría.",
    );
  });
  it("sin movimientos ni apuntes no hay nota", () => {
    expect(destNote(u(0, 2, 0))).toBe("");
  });
});

describe("sameColor", () => {
  it("avisa si otra de su lado ya tiene ese color", () => {
    expect(sameColor("violeta", ["Suscripciones"])).toBe("Violeta, como Suscripciones. Se distinguen por el icono.");
    expect(sameColor("verde", ["Super", "Nómina"])).toBe("Verde, como Super y Nómina. Se distinguen por el icono.");
    expect(sameColor("gris", [])).toBe("Gris.");
  });
});

describe("saveMessage", () => {
  it("dice lo que ha cambiado", () => {
    expect(saveMessage({ oldName: "Super", name: "Supermercado", activated: false })).toBe("Super ahora se llama Supermercado");
    expect(saveMessage({ oldName: "Super", name: "Super", activated: false })).toBe("Super guardada");
    expect(saveMessage({ oldName: "Regalos", name: "Regalos", activated: true })).toBe("Regalos activada");
  });
});
