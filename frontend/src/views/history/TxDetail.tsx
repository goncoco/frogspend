import type { CSSProperties } from "react";
import { accountLabel, dayLine, eur, merchant, paidDay, route } from "../../format";
import type { TxDetail, TxEvent } from "../../types";
import { categoryVars } from "../../ui/categoryColors";
import { Icon } from "../../ui/icons";
import { Button } from "../../ui/primitives";
import { describeState, stamp, stateIcon, eventWho } from "./describe";

/** Ficha de un movimiento: sus datos, cómo está ahora y la línea de tiempo de cambios. */
export function TxDetailView(props: { detail: TxDetail; onBack: () => void; onReclassify: () => void }) {
  const { tx, events } = props.detail;
  const s = tx.state;
  const income = Number(tx.amount_eur) > 0;
  const { icon, color } = stateIcon(tx);
  const split = s.persons.length > 0 && s.category !== null;
  const notes = [
    s.is_exceptional && "Excepcional",
    s.is_refund && `Devolución: resta de ${s.category}`,
    s.category === null && s.type !== "transfer" && (income ? "No cuenta como ingreso" : "No cuenta como gasto"),
    s.type === "transfer" && "Fuera de las cifras",
  ].filter(Boolean);
  const today = new Date();
  const cardTx = { ...tx, hint: null };

  return (
    <div className="history">
      <div className="bar">
        <Button variant="ghost" onClick={props.onBack}>
          ← Historial
        </Button>
      </div>
      <div className="history-scroll">
        <div className="history-page">
          <div className="fhead">
            <span className="bank">
              <Icon name="banco" size={16} />
              {accountLabel(tx.account)}
            </span>
            <div className={`amount ${income ? "pos" : "neg"}`}>{eur(tx.amount_eur)}</div>
            <div className="merchant">{merchant(tx)}</div>
            <div className="when">{dayLine(paidDay(tx), tx.booked_time, today)}</div>
            <div className="route">{route(cardTx)}</div>
            <div className="raw">{tx.description_raw}</div>
          </div>

          <h2>Ahora</h2>
          <div className="now">
            <div className="nc cat" style={categoryVars(color) as CSSProperties}>
              <Icon name={icon} size={22} />
              <span className="nm">
                <b>{s.type === "transfer" || s.category === null ? describeState(s, income) : (s.is_refund ? "Devolución · " : "") + s.category}</b>
                {notes.length > 0 && <small>{notes.join(" · ")}</small>}
              </span>
            </div>
            {split && (
              <>
                <div className="na">
                  <span>Tu parte</span>
                  <b>{eur(tx.mine).slice(1)}</b>
                </div>
                {s.persons.map((p) => (
                  <div className="na" key={p.id}>
                    <span>
                      {p.name} · {p.kind === "invited" ? "le invitas" : p.kind === "owed" ? "te debe" : "te paga"}
                    </span>
                    <b className={p.kind === "invited" ? "soft" : undefined}>{eur(p.amount).slice(1)}</b>
                  </div>
                ))}
              </>
            )}
          </div>

          <Button variant="primary" className="btn-block" onClick={props.onReclassify}>
            Reclasificar
          </Button>

          <h2>Cambios</h2>
          <ol className="tl">
            {events.map((e, i) => (
              <li key={e.id} className={i === 0 ? "first" : undefined}>
                <EventLine event={e} income={income} today={today} />
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}

function EventLine({ event: e, income, today }: { event: TxEvent; income: boolean; today: Date }) {
  const when = stamp(e.at, today);
  if (e.kind === "import")
    return (
      <>
        <b>Importado</b>
        <small>{e.file_name ? `${e.file_name} · ${when}` : when}</small>
      </>
    );
  if (e.kind === "undo")
    return (
      <>
        <b>Deshecho: vuelve a {describeState(e.after, income)}</b>
        <small>
          {eventWho(e)} · {when}
        </small>
      </>
    );
  return (
    <>
      <b>
        {e.before ? describeState(e.before, income) : "Pendiente"} <span className="tl-arrow">→</span> {describeState(e.after, income)}
      </b>
      <small>
        {eventWho(e)} · {when}
      </small>
    </>
  );
}
