import { describe, expect, it } from "vitest";
import { categoryVars, COLORS } from "./categoryColors";
import { CATEGORY_ICONS, hasIcon } from "./icons";

describe("tono de categoría por color elegido", () => {
  it("naranja es el tono de Comer fuera", () => {
    expect(categoryVars("naranja")).toEqual({ "--c-light": "#B85A1E", "--c-dark": "#D98A55" });
  });

  it("un color desconocido se ve gris", () => {
    expect(categoryVars("fucsia")).toEqual(categoryVars("gris"));
  });

  it("un nombre de categoría no es un color", () => {
    expect(categoryVars("Comer fuera")).toEqual(categoryVars("gris"));
  });

  it("hay 12 colores con nombre para mostrar", () => {
    expect(COLORS.map((c) => c.id)).toEqual([
      "verde", "naranja", "rosa", "indigo", "azul", "marron", "turquesa", "rojo", "violeta", "ocre", "lima", "gris",
    ]);
    expect(COLORS.find((c) => c.id === "indigo")?.name).toBe("Índigo");
  });
});

describe("iconos elegibles", () => {
  it("son 25 y todos tienen trazado", () => {
    expect(CATEGORY_ICONS).toHaveLength(25);
    expect(CATEGORY_ICONS.every(hasIcon)).toBe(true);
    expect(CATEGORY_ICONS).toContain("huella");
    expect(CATEGORY_ICONS).not.toContain("movimiento");
  });

  it("Movimiento tiene icono propio aunque no se elija", () => {
    expect(hasIcon("movimiento")).toBe(true);
  });
});
