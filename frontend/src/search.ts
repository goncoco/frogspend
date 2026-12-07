/** Buscar a una persona por su apodo y sus nombres del banco a la vez. */

const words = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter(Boolean);

/** Cada palabra buscada es el principio de alguna palabra del apodo o de un nombre del banco.
 * "miguel blanco", "pollo" y "migu bla" encuentran a Pollo (Miguel Ángel Blanco). */
export function matchesPerson(p: { name: string; aliases: string[] }, query: string): boolean {
  const own = [p.name, ...p.aliases].flatMap(words);
  return words(query).every((q) => own.some((w) => w.startsWith(q)));
}
