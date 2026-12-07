import { useMemo, useRef, useState } from "react";
import { api } from "../../api";
import { eur } from "../../format";
import type { Category, ClassifyBody, Person, TxDetail } from "../../types";
import { Button } from "../../ui/primitives";
import { categoryBody, isUnchanged, keepAllocations, personBody, pickLabel, refundBlocked, splitBlocked } from "../classify/body";
import { CategoryGrid, OptionsRow, TxCard, type Context, type Target } from "../classify/parts";
import { MOVIMIENTO_LOOK } from "../../ui/categoryColors";
import { PeopleRow, PersonPicker, SplitSheet, type Who } from "../classify/people";
import { describeState, stamp, toCardTx } from "./describe";

/**
 * Reclasificar (§6.5): la tarjeta de Clasificar sobre un movimiento ya clasificado. Empieza con
 * su estado de hoy (interruptores, devolución, división y persona) y guarda por el mismo
 * POST /classify, que deja su evento. Si no cambia nada, no se manda.
 */
export function Reclassify(props: {
  detail: TxDetail;
  persons: Person[];
  categories: Category[];
  onBack: () => void;
  onSaved: (label: string) => void;
  say: (msg: string) => void;
  fail: (e: unknown) => void;
}) {
  const { detail, say } = props;
  const state = detail.tx.state;
  const income = Number(detail.tx.amount_eur) > 0;
  const personOnly = state.category === null && state.type !== "transfer" && state.persons.length > 0;
  const tx = useMemo(
    () => ({ ...toCardTx(detail.tx), person_hint: personOnly ? state.persons[0].id : detail.tx.person_hint }),
    [detail.tx, personOnly, state.persons],
  );
  const [exceptional, setExceptional] = useState(state.is_exceptional);
  const [refund, setRefund] = useState(state.is_refund);
  const [rule, setRule] = useState(false);
  const [ruleAmount, setRuleAmount] = useState(false);
  const [sheet, setSheet] = useState<"split" | "picker" | null>(null);
  const busy = useRef(false);
  const keep = keepAllocations(state);

  const gridKind = !income || refund ? "expense" : "income";
  const grid = props.categories.filter((c) => c.kind === gridKind).sort((a, b) => a.position - b.position);
  const current = props.categories.find((c) => c.id === state.category_id);
  const hint: Target | null = state.type === "transfer" ? { kind: "transfer" } : current ? { kind: "category", category: current } : null;

  // La fecha es la del cambio que da el origen, no la de un deshacer posterior
  const by = detail.tx.origin.actor === "rule" ? `lo puso la regla «${detail.tx.origin.rule_value}»` : "lo pusiste tú";
  const day = detail.tx.origin.at ? stamp(detail.tx.origin.at, new Date()).split(",")[0] : "";
  const context: Context = {
    icon: state.type === "transfer" ? MOVIMIENTO_LOOK : (current ?? null),
    text: `Ahora en ${describeState(state, income)} · ${by}${day === "hoy" || day === "ayer" ? ` ${day}` : day ? ` el ${day}` : ""}`,
  };

  async function send(body: ClassifyBody, label: string) {
    if (isUnchanged(state, body)) {
      say("Sin cambios");
      return props.onBack();
    }
    if (busy.current) return;
    busy.current = true;
    try {
      await api.classify(detail.tx.id, body);
      props.onSaved(`${label} · reclasificado`);
    } catch (e) {
      props.fail(e);
    } finally {
      busy.current = false;
    }
  }

  function pick(target: Target) {
    if (rule && target.kind === "transfer") return say("Una regla no puede marcar Movimiento");
    if (rule && refund) return say("Una regla no puede marcar Reembolso");
    if (target.kind === "transfer" && keep.length) return say("Un Movimiento no se reparte: quita antes la división en Dividir");
    const body = categoryBody({ income, target, exceptional, refund, rule: rule ? { withAmount: ruleAmount } : null, keep });
    void send(body, pickLabel(target, body, eur(detail.tx.amount_eur).slice(1)));
  }

  function payPerson(who: Who) {
    if (rule) return say("Una regla no puede repartir con personas");
    const amount = Math.abs(Number(detail.tx.amount_eur)).toFixed(2);
    const pretty = eur(detail.tx.amount_eur).slice(1);
    void send(personBody(income, who, amount), income ? `${who.name} te pagó ${pretty}` : `Pagaste ${pretty} a ${who.name}`);
  }

  const initial = personOnly
    ? undefined
    : state.persons.map((p) => ({ who: { id: p.id, name: p.name }, invited: p.kind === "invited", cents: Math.round(Number(p.amount) * 100) }));

  return (
    <div className="classify">
      <div className="bar">
        <Button variant="ghost" onClick={props.onBack}>
          ← Ficha
        </Button>
        <span className="count">Reclasificar</span>
        <span className="bar-spacer" />
      </div>
      <TxCard
        tx={tx}
        context={context}
        rule={{ on: rule, concept: tx.concept, amount: eur(detail.tx.amount_eur).slice(1), withAmount: ruleAmount, onAmount: setRuleAmount }}
      />
      {tx.person_like && <PeopleRow tx={tx} persons={props.persons} onPick={(p) => payPerson(p)} onOther={() => setSheet("picker")} />}
      <OptionsRow
        income={income}
        exceptional={exceptional}
        rule={rule}
        splitCount={personOnly ? 0 : state.persons.length}
        onExceptional={setExceptional}
        onRule={setRule}
        onSplit={() => {
          const blocked = splitBlocked(rule, refund);
          return blocked ? say(blocked) : setSheet("split");
        }}
      />
      <CategoryGrid
        categories={grid}
        hint={hint}
        income={gridKind === "income"}
        refund={income ? { on: refund, onChange: setRefund, blocked: refundBlocked(keep.length) } : undefined}
        onPick={pick}
      />
      {sheet === "picker" && (
        <PersonPicker
          title={income ? "¿Quién te paga?" : "¿A quién pagas?"}
          persons={props.persons}
          learnFrom={tx.counterparty && !detail.tx.person_hint ? tx.counterparty : null}
          onClose={() => setSheet(null)}
          onPick={payPerson}
        />
      )}
      {sheet === "split" && (
        <SplitSheet
          tx={tx}
          persons={props.persons}
          categories={props.categories.filter((c) => c.kind === (income ? "income" : "expense")).sort((a, b) => a.position - b.position)}
          hintCategoryId={current?.id ?? null}
          exceptional={exceptional}
          initial={initial}
          onClose={() => setSheet(null)}
          onSave={(r) =>
            void send(
              { type: income ? "income" : "expense", category_id: r.categoryId, is_exceptional: r.exceptional, is_refund: false, allocations: r.allocations },
              r.label,
            )
          }
        />
      )}
    </div>
  );
}
