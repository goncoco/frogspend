import type { CSSProperties } from "react";
import type { CategoryLook } from "../types";

/**
 * Paleta de categorías de la guía: [claro, oscuro]. Cada categoría guarda el color que elige el usuario
 * (paso 6b-2); el nombre de la categoría nunca decide el tono. Desconocido → gris.
 */
export const COLORS: { id: string; name: string; light: string; dark: string }[] = [
  { id: "verde", name: "Verde", light: "#1F8A4C", dark: "#5CC98A" },
  { id: "naranja", name: "Naranja", light: "#B85A1E", dark: "#D98A55" },
  { id: "rosa", name: "Rosa", light: "#B8336F", dark: "#E68BB9" },
  { id: "indigo", name: "Índigo", light: "#4A50B8", dark: "#A0A4EE" },
  { id: "azul", name: "Azul", light: "#1E6FC0", dark: "#7AB7EE" },
  { id: "marron", name: "Marrón", light: "#8B6A4E", dark: "#CDA886" },
  { id: "turquesa", name: "Turquesa", light: "#008377", dark: "#4FD1C5" },
  { id: "rojo", name: "Rojo", light: "#C9302C", dark: "#F08A85" },
  { id: "violeta", name: "Violeta", light: "#6E43C4", dark: "#B99CF0" },
  { id: "ocre", name: "Ocre", light: "#A67C00", dark: "#E6C55A" },
  { id: "lima", name: "Lima", light: "#5A8F0E", dark: "#B2D867" },
  { id: "gris", name: "Gris", light: "#687679", dark: "#A3B0B3" },
];

/** Movimiento no es una categoría: tiene su tono propio y no se elige. */
const MOVIMIENTO: [string, string] = ["#4F6266", "#93A6AA"];

const BY_ID = new Map(COLORS.map((c) => [c.id, [c.light, c.dark] as [string, string]]));

/** Variables CSS para un elemento de categoría: el CSS elige claro u oscuro con prefers-color-scheme. */
export function categoryVars(color: string): Record<string, string> {
  const [light, dark] = color === "movimiento" ? MOVIMIENTO : (BY_ID.get(color) ?? BY_ID.get("gris")!);
  return { "--c-light": light, "--c-dark": dark };
}

export const MOVIMIENTO_LOOK: CategoryLook = { color: "movimiento", icon: "movimiento" };
export const OTROS_LOOK: CategoryLook = { color: "gris", icon: "otros" };

/** El estilo de un elemento pintado con el color de una categoría. */
export const lookVars = (look: CategoryLook) => categoryVars(look.color) as CSSProperties;
