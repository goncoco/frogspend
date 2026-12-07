import { describe, expect, it } from "vitest";
import { matchesPerson } from "./search";

const pollo = { name: "Pollo", aliases: ["Miguel Ángel Blanco"] };

describe("matchesPerson", () => {
  it("por apodo", () => expect(matchesPerson(pollo, "pollo")).toBe(true));
  it("por nombre completo sin acentos", () => expect(matchesPerson(pollo, "miguel angel blanco")).toBe(true));
  it("por parte del nombre, saltando palabras", () => expect(matchesPerson(pollo, "Miguel Blanco")).toBe(true));
  it("por el principio de una palabra", () => expect(matchesPerson(pollo, "migu bla")).toBe(true));
  it("mezclando apodo y nombre", () => expect(matchesPerson(pollo, "pollo blanco")).toBe(true));
  it("vacío casa con todos", () => expect(matchesPerson(pollo, "  ")).toBe(true));
  it("una palabra que no está no casa", () => expect(matchesPerson(pollo, "miguel garcia")).toBe(false));
  it("no casa por trozos de en medio", () => expect(matchesPerson(pollo, "llo")).toBe(false));
});
