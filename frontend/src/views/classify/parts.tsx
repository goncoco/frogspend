import { accountLabel, dayLine, eur, merchant, paidDay, route, shortDay } from "../../format";
import type { Category, CategoryLook, Tx } from "../../types";
import { lookVars, MOVIMIENTO_LOOK } from "../../ui/categoryColors";
import { Icon } from "../../ui/icons";
import { Button, Switch } from "../../ui/primitives";

/** Lo que resalta la pista: una categoría, Movimiento o nada. */
export type Target = { kind: "category"; category: Category } | { kind: "transfer" };

export const MOVIMIENTO = "Movimiento";

export function targetLabel(t: Target): string {
  return t.kind === "transfer" ? MOVIMIENTO : t.category.name;
}

export function targetLook(t: Target): CategoryLook {
  return t.kind === "transfer" ? MOVIMIENTO_LOOK : t.category;
}

export interface Context {
  icon: CategoryLook | null;
  text: string;
  /** Se queda aunque la regla ocupe su sitio: «Tu regla de este concepto es solo para 2,99 €». */
  keep?: boolean;
}

/** Crear regla en la tarjeta: concepto exacto e importe opcional (guía, «Crear regla en la tarjeta»). */
export interface CardRule {
  on: boolean;
  concept: string;
  /** El importe del movimiento, formateado y en positivo. */
  amount: string;
  withAmount: boolean;
  onAmount: (v: boolean) => void;
}

export function TxCard(props: {
  tx: Tx;
  context: Context;
  rule: CardRule;
}) {
  const { tx, context, rule } = props;
  const expense = Number(tx.amount_eur) < 0;
  return (
    <article className="card">
      <span className="bank">
        <Icon name="banco" size={16} />
        {accountLabel(tx.account)}
      </span>
      <div className={`amount ${expense ? "neg" : "pos"}`}>{eur(tx.amount_eur)}</div>
      <div className="merchant">{merchant(tx)}</div>
      <div className="when">{dayLine(paidDay(tx), tx.booked_time, new Date())}</div>
      {!rule.on && <div className="route">{route(tx)}</div>}
      {rule.on ? (
        <div className="rule">
          <span>
            Regla: concepto exacto <b>«{rule.concept}»</b> → lo que toques
          </span>
          <Switch label={`Solo si son ${rule.amount}`} checked={rule.withAmount} onChange={rule.onAmount} />
        </div>
      ) : (
        <div className="raw">{tx.description_raw}</div>
      )}
      {(!rule.on || context.keep) && <div className="ctx">
        {context.icon && (
          <span className="cat ctx-icon" style={lookVars(context.icon)}>
            <Icon name={context.icon.icon} size={18} />
          </span>
        )}
        {context.text}
      </div>}
    </article>
  );
}

/** En un gasto: Excepcional, Crear regla y Dividir. En un ingreso no hay interruptor de
 * reembolso: la devolución es una casilla de la cuadrícula. */
export function OptionsRow(props: {
  income: boolean;
  exceptional: boolean;
  rule: boolean;
  onExceptional: (v: boolean) => void;
  onRule: (v: boolean) => void;
  onSplit: () => void;
  /** Reclasificar: personas de la división de hoy. */
  splitCount?: number;
}) {
  return (
    <div className="opts">
      {!props.income && <Switch label="Excepcional" checked={props.exceptional} onChange={props.onExceptional} />}
      <Switch label="Crear regla" checked={props.rule} onChange={props.onRule} />
      <Button round onClick={props.onSplit}>
        {props.splitCount ? `Dividir · ${props.splitCount}` : "Dividir"}
      </Button>
    </div>
  );
}

export function CategoryGrid(props: {
  categories: Category[];
  hint: Target | null;
  income: boolean;
  /** Ingreso: "income" enseña las de ingreso y la casilla Devolución; "refund", las de gasto.
   * `blocked` apaga la casilla Devolución y dice por qué en su segunda línea. */
  refund?: { on: boolean; onChange: (v: boolean) => void; blocked?: string | null };
  /** Casillas más bajas mientras se ve el aviso de regla aplicable, para que no se salga la tarjeta. */
  tight?: boolean;
  onPick: (t: Target) => void;
}) {
  const isHint = (t: Target) =>
    props.hint !== null &&
    (t.kind === "transfer" ? props.hint.kind === "transfer" : props.hint.kind === "category" && props.hint.category.id === t.category.id);
  const transfer: Target = { kind: "transfer" };
  if (props.refund?.on)
    return (
      <>
        <div className="refund-bar">
          <span>¿Qué gasto te devuelven?</span>
          <Button variant="ghost" onClick={() => props.refund!.onChange(false)}>
            ← Ingresos
          </Button>
        </div>
        <div className={`grid${props.tight ? " tight" : ""}`}>
          {props.categories.map((c) => {
            const t: Target = { kind: "category", category: c };
            return (
              <button key={c.id} type="button" className={`tile cat${isHint(t) ? " hint" : ""}`} style={lookVars(c)} onClick={() => props.onPick(t)}>
                <Icon name={c.icon} />
                <span>{c.name}</span>
              </button>
            );
          })}
        </div>
      </>
    );
  return (
    <div className={`grid${props.income ? " income" : ""}${props.tight ? " tight" : ""}`}>
      {props.categories.map((c) => {
        const t: Target = { kind: "category", category: c };
        return (
          <button key={c.id} type="button" className={`tile cat${isHint(t) ? " hint" : ""}`} style={lookVars(c)} onClick={() => props.onPick(t)}>
            <Icon name={c.icon} />
            <span>{c.name}</span>
          </button>
        );
      })}
      {props.refund && (
        <button
          type="button"
          className={`tile alt wide${props.refund.blocked ? " off" : ""}`}
          aria-disabled={props.refund.blocked ? true : undefined}
          onClick={() => !props.refund!.blocked && props.refund!.onChange(true)}
        >
          <Icon name="devolucion" />
          <span className="alt-text">
            Me devuelven un gasto
            <small>{props.refund.blocked ?? "no es ingreso: resta de ese gasto"}</small>
          </span>
        </button>
      )}
      <button type="button" className={`tile cat wide${isHint(transfer) ? " hint" : ""}`} style={lookVars(MOVIMIENTO_LOOK)} onClick={() => props.onPick(transfer)}>
        <Icon name={MOVIMIENTO_LOOK.icon} />
        <span>{MOVIMIENTO}</span>
      </button>
    </div>
  );
}

export function RuleBanner(props: { value: string; count: number; onApply: () => void; onDismiss: () => void }) {
  return (
    <div className="banner" role="status">
      <p>
        <b>«{props.value}»</b>
        <small>{props.count === 1 ? "1 pendiente más" : `${props.count} pendientes más`}</small>
      </p>
      <Button variant="primary" onClick={props.onApply}>
        Aplicar a {props.count}
      </Button>
      <button type="button" className="banner-x" aria-label="Ahora no" onClick={props.onDismiss}>
        ×
      </button>
    </div>
  );
}

export function PendingList(props: {
  queue: Tx[];
  lastDone: string | null;
  onUndo: () => void;
  onPick: (id: string) => void;
  onBack: () => void;
}) {
  return (
    <div className="list">
      <div className="bar">
        <Button variant="ghost" onClick={props.onBack}>
          ← Clasificar
        </Button>
        <span className="count">
          {props.queue.length} {props.queue.length === 1 ? "pendiente" : "pendientes"}
        </span>
      </div>
      {props.lastDone && (
        <div className="list-undo">
          <Button onClick={props.onUndo}>Deshacer el último: {props.lastDone}</Button>
        </div>
      )}
      <ul className="rows">
        {props.queue.map((t) => (
          <li key={t.id}>
            <button type="button" className="row" onClick={() => props.onPick(t.id)}>
              <span className="row-day">{shortDay(paidDay(t))}</span>
              <span className="row-main">
                <span className="row-name">{merchant(t)}</span>
                <span className="row-bank">{accountLabel(t.account)}</span>
              </span>
              <span className={`row-amount ${Number(t.amount_eur) < 0 ? "neg" : "pos"}`}>{eur(t.amount_eur)}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
