import { useMemo, useState } from "react";
import { eur } from "../../format";
import { equalSplit, money, parseAmount, signedMoney, splitCalc, toApi } from "../../money";
import { matchesPerson } from "../../search";
import type { AllocationBody, Category, Person, Tx } from "../../types";
import { lookVars } from "../../ui/categoryColors";
import { Icon } from "../../ui/icons";
import { AmountInput, Button, Initial, Sheet, Switch } from "../../ui/primitives";

/** Una persona ya existente o una nueva que se crea al guardar. */
export type Who = { id: string; name: string } | { id: null; name: string };

const cents = (s: string) => Math.round(Number(s) * 100);

/** Color del saldo de una persona desde su punto de vista (decisión de diseño): verde si le
 * debes (ella está a favor), rojo si te debe. Los totales de Personas van desde el tuyo. */
export function personTone(balanceCents: number): string {
  return balanceCents > 0 ? "neg" : balanceCents < 0 ? "pos" : "muted";
}

/** El saldo solo, sin texto, en el color de la persona. */
export function Balance({ balance }: { balance: string }) {
  const c = cents(balance);
  return <span className={personTone(c)}>{signedMoney(c, personTone(c))}</span>;
}

/** Botones de persona de la tarjeta (A1): solo en Bizums y transferencias. Saldo de hoy. */
export function PeopleRow(props: { tx: Tx; persons: Person[]; onPick: (p: Person) => void; onOther: () => void }) {
  const income = Number(props.tx.amount_eur) > 0;
  const list = useMemo(() => {
    const hint = props.persons.find((p) => p.id === props.tx.person_hint);
    const owing = props.persons
      .filter((p) => p.id !== hint?.id && (income ? cents(p.balance) > 0 : cents(p.balance) < 0))
      .sort((a, b) => Math.abs(cents(b.balance)) - Math.abs(cents(a.balance)));
    return (hint ? [hint, ...owing] : owing).slice(0, 3);
  }, [props.persons, props.tx.person_hint, income]);
  return (
    <>
      <p className="people-label">
        {income ? "Si te paga una persona, tócala: no cuenta como ingreso" : "Si pagas a una persona, tócala: no cuenta como gasto"}
      </p>
      <div className="people" aria-label="Personas">
        {list.map((p) => (
          <button key={p.id} type="button" className={`person-chip${p.id === props.tx.person_hint ? " hint" : ""}`} onClick={() => props.onPick(p)}>
            <b>{p.name}</b>
            <small>
              <Balance balance={p.balance} />
            </small>
          </button>
        ))}
        <button type="button" className="person-chip other" aria-label="Otra persona" onClick={props.onOther}>
          <Icon name="persona-mas" size={24} />
        </button>
      </div>
    </>
  );
}

/** Selector de persona: busca por apodo y deja crear una nueva, que se crea al guardar. */
export function PersonPicker(props: {
  title: string;
  persons: Person[];
  exclude?: string[];
  learnFrom?: string | null;
  closeLabel?: string;
  onPick: (who: Who) => void;
  onClose: () => void;
}) {
  const [q, setQ] = useState("");
  const query = q.trim().toLowerCase();
  const fold = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const list = props.persons.filter((p) => !props.exclude?.includes(p.id) && matchesPerson(p, q));
  const exact = props.persons.some((p) => fold(p.name) === fold(query));
  return (
    <Sheet title={props.title} label={props.title} onClose={props.onClose} closeLabel={props.closeLabel}>
      {props.learnFrom && (
        <p className="sheet-note">
          En el banco: <b className="ink">{props.learnFrom}</b>. Lo guardaré como su nombre en el banco.
        </p>
      )}
      <input className="field" autoComplete="off" placeholder="Apodo" aria-label="Apodo" value={q} onChange={(e) => setQ(e.target.value)} />
      <div className="picker-list">
        {list.map((p) => (
          <button key={p.id} type="button" className="picker-row" onClick={() => props.onPick({ id: p.id, name: p.name })}>
            <Initial name={p.name} />
            <span className="picker-name">{p.name}</span>
            <span className="picker-sub">
              <Balance balance={p.balance} />
            </span>
          </button>
        ))}
        {query && !exact && (
          <button type="button" className="picker-row create" onClick={() => props.onPick({ id: null, name: q.trim().replace(/\s+/g, " ") })}>
            <Initial name="+" plus />
            <span className="picker-name">Crear «{q.trim()}»</span>
          </button>
        )}
      </div>
    </Sheet>
  );
}

interface Row {
  key: number;
  who: Who;
  invited: boolean;
  raw: string;
}

const toInput = (c: number) => (c ? (c / 100).toFixed(2).replace(".", ",") : "");

/** Hoja Dividir (B2): tu parte es lo que queda; tocar una categoría guarda. */
export function SplitSheet(props: {
  tx: Tx;
  persons: Person[];
  categories: Category[];
  hintCategoryId: string | null;
  exceptional: boolean;
  /** Reclasificar: la división de hoy. Sin ella, empieza con la persona que encaja, si la hay. */
  initial?: { who: Who; invited: boolean; cents: number }[];
  onSave: (r: { categoryId: string | null; exceptional: boolean; allocations: AllocationBody[]; label: string; persons: boolean }) => void;
  onClose: () => void;
}) {
  const { tx } = props;
  const income = Number(tx.amount_eur) > 0;
  const total = Math.abs(cents(tx.amount_eur));
  const hinted = props.persons.find((p) => p.id === tx.person_hint);
  const [rows, setRows] = useState<Row[]>(() =>
    props.initial
      ? props.initial.map((r, i) => ({ key: i, who: r.who, invited: r.invited, raw: toInput(r.cents) }))
      : hinted
        ? [{ key: 0, who: { id: hinted.id, name: hinted.name }, invited: false, raw: "" }]
        : [],
  );
  const [exceptional, setExceptional] = useState(props.exceptional);
  const [picking, setPicking] = useState(false);
  const calc = splitCalc(total, rows.map((r) => ({ name: r.who.name, cents: parseAmount(r.raw) })));

  if (picking)
    return (
      <PersonPicker
        title="Añadir persona"
        persons={props.persons}
        exclude={rows.map((r) => r.who.id).filter((id): id is string => id !== null)}
        closeLabel="← Volver"
        onClose={() => setPicking(false)}
        onPick={(who) => {
          setRows((rs) => [...rs, { key: Date.now(), who, invited: false, raw: "" }]);
          setPicking(false);
        }}
      />
    );

  const update = (key: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const equal = () => {
    const parts = equalSplit(total, rows.length, !income);
    setRows((rs) => rs.map((r, i) => ({ ...r, raw: toInput(parts[i]) })));
  };
  const save = (category: Category | null) => {
    if (calc.error) return;
    const allocations: AllocationBody[] = rows.map((r) => ({
      kind: income ? "person_payment" : r.invited ? "invited" : "owed",
      amount: toApi(parseAmount(r.raw)),
      ...(r.who.id ? { person_id: r.who.id } : { person_name: r.who.name }),
    }));
    const names = rows.map((r) => r.who.name);
    const who = names.length > 1 ? `${names.slice(0, -1).join(", ")} y ${names.at(-1)}` : names[0];
    const label = category
      ? `${category.name}${!income && exceptional ? " · excepcional" : ""} · tu parte ${money(calc.mine)}`
      : `Repartido entre ${who}`;
    props.onSave({ categoryId: category?.id ?? null, exceptional: !income && exceptional, allocations, label, persons: true });
  };

  const title = (
    <>
      Dividir <span className={income ? "pos" : "neg"}>{eur(tx.amount_eur)}</span>
    </>
  );
  return (
    <Sheet title={title} label="Dividir" onClose={props.onClose}>
      <p className="sheet-sub">{tx.counterparty ?? tx.title ?? tx.description_raw}</p>
      <div className="split-rows">
        <div className="split-row">
          <span className="split-name">
            {income ? "Ingreso tuyo" : "Mi parte"}
            <small>lo que queda</small>
          </span>
          <span className="split-mine">{calc.mine < 0 ? `−${money(calc.mine)}` : money(calc.mine)}</span>
        </div>
        {rows.map((r) => (
          <div className="split-row" key={r.key}>
            <span className="split-name">{r.who.name}</span>
            {income ? (
              <span className="split-fixed">me paga</span>
            ) : (
              <span className="split-switch">
                <Switch label="Invito" checked={r.invited} onChange={(v) => update(r.key, { invited: v })} />
              </span>
            )}
            <AmountInput id={`split-${r.key}`} label={`Importe de ${r.who.name}`} value={r.raw} onChange={(v) => update(r.key, { raw: v })} />
            <button type="button" className="split-remove" aria-label={`Quitar a ${r.who.name}`} onClick={() => setRows((rs) => rs.filter((x) => x.key !== r.key))}>
              ×
            </button>
          </div>
        ))}
      </div>
      <div className="split-actions">
        <Button onClick={equal} disabled={!rows.length}>
          ÷ A partes iguales
        </Button>
        <Button onClick={() => setPicking(true)}>+ Persona</Button>
      </div>
      {calc.error ? <p className="sheet-err">{calc.error}</p> : <p className="sheet-ok">Suma {money(total)} · cuadra</p>}
      {income && !calc.error && calc.mine === 0 ? (
        <Button variant="primary" className="btn-block" onClick={() => save(null)}>
          Guardar
        </Button>
      ) : (
        <>
          <div className="split-cat">
            <span className="lbl">{income ? "Categoría de tu parte" : "Categoría de tu parte e invitados"} · toca para guardar</span>
            {!income && (
              <span className="split-switch">
                <Switch label="Excepcional" checked={exceptional} onChange={setExceptional} />
              </span>
            )}
          </div>
          <div className={`grid mini${income ? " income" : ""}`}>
            {props.categories.map((c) => (
              <button
                key={c.id}
                type="button"
                className={`tile cat${c.id === props.hintCategoryId ? " hint" : ""}`}
                style={lookVars(c)}
                aria-disabled={Boolean(calc.error)}
                onClick={() => save(c)}
              >
                <Icon name={c.icon} size={17} />
                <span>{c.name}</span>
              </button>
            ))}
          </div>
        </>
      )}
    </Sheet>
  );
}
