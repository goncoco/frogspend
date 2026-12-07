import { signedMoney } from "../../money";
import type { Person } from "../../types";
import "./persons.css";

const cents = (s: string) => Math.round(Number(s) * 100);
const people = (n: number) => (n === 1 ? "1 persona" : `${n} personas`);

/**
 * Las dos cajas «Te deben» y «Debes» con el saldo de hoy, desde tu punto de vista
 * (guía: Pestaña Personas). Personas las enseña arriba; Inicio, al final y como botones.
 */
export function PersonTotals({ list, onClick }: { list: Person[]; onClick?: () => void }) {
  const pos = list.filter((p) => cents(p.balance) > 0);
  const neg = list.filter((p) => cents(p.balance) < 0);
  const sumPos = pos.reduce((a, p) => a + cents(p.balance), 0);
  const sumNeg = neg.reduce((a, p) => a + cents(p.balance), 0);
  const Box = onClick ? "button" : "div";
  const extra = onClick ? { type: "button" as const, onClick } : {};
  return (
    <div className="totals">
      <Box className="total" {...extra}>
        <span className="sub">Te deben</span>
        <span className={`big ${sumPos ? "pos" : "muted"}`}>{signedMoney(sumPos, sumPos ? "pos" : "muted")}</span>
        <span className="sub">{sumPos ? people(pos.length) : "Nadie"}</span>
      </Box>
      <Box className="total" {...extra}>
        <span className="sub">Debes</span>
        <span className={`big ${sumNeg ? "neg" : "muted"}`}>{signedMoney(sumNeg, sumNeg ? "neg" : "muted")}</span>
        <span className="sub">{sumNeg ? `a ${people(neg.length)}` : "A nadie"}</span>
      </Box>
    </div>
  );
}
