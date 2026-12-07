import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { api, ApiError } from "../../api";
import { eur } from "../../format";
import { chronological, createInflight, initial, position, reduce } from "../../session";
import type { Category, ClassifyBody, Person, Tx } from "../../types";
import { Button, EmptyState, Pill, usePill } from "../../ui/primitives";
import { categoryBody, personBody, pickLabel, splitBlocked } from "./body";
import { CategoryGrid, OptionsRow, PendingList, RuleBanner, TxCard, targetLabel, targetLook, type Context, type Target } from "./parts";
import { MOVIMIENTO_LOOK } from "../../ui/categoryColors";
import { PeopleRow, PersonPicker, SplitSheet, type Who } from "./people";
import "./classify.css";

interface Flags {
  exceptional: boolean;
  refund: boolean;
  rule: boolean;
  ruleAmount: boolean;
}

const KEYS = ["Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit6", "Digit7", "Digit8", "Digit9", "Digit0", "Minus", "Equal"];

function freshFlags(tx: Tx | undefined): Flags {
  const income = tx ? Number(tx.amount_eur) > 0 : false;
  return {
    exceptional: false,
    refund: Boolean(income && tx?.hint?.last_is_refund),
    rule: false,
    ruleAmount: false,
  };
}

export default function ClassifyView(props: {
  active: boolean;
  /** Sube al importar desde Ajustes: hay pendientes nuevos que traer. */
  reloadKey: number;
  onPendingChange: (n: number) => void;
  onUnauthorized: () => void;
}) {
  const { active, reloadKey, onPendingChange, onUnauthorized } = props;
  const [state, dispatch] = useReducer(reduce, initial);
  const [categories, setCategories] = useState<Category[]>([]);
  const [load, setLoad] = useState<"loading" | "ok" | string>("loading");
  const [mode, setMode] = useState<"card" | "list">("card");
  const [flags, setFlags] = useState<Flags>(freshFlags(undefined));
  const [banner, setBanner] = useState<{ ruleId: string; txId: string; value: string; count: number } | null>(null);
  const [persons, setPersons] = useState<Person[]>([]);
  const [sheet, setSheet] = useState<"split" | "picker" | null>(null);
  const { pill, show, hide } = usePill();
  // Clasificaciones en vuelo: deshacer espera a que la suya haya llegado al servidor
  const inflight = useRef(createInflight());

  const tx = state.queue[0];
  const income = tx ? Number(tx.amount_eur) > 0 : false;

  const fail = useCallback(
    (e: unknown, prefix = "") => {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      show(prefix + (e instanceof Error ? e.message : "Error desconocido"));
    },
    [onUnauthorized, show],
  );

  const reload = useCallback(async () => {
    setLoad("loading");
    try {
      const [txs, cats, people] = await Promise.all([api.pending(), api.categories(), api.persons()]);
      setCategories(cats);
      setPersons(people);
      dispatch({ kind: "load", txs });
      setLoad("ok");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      setLoad(e instanceof Error ? e.message : "Error desconocido");
    }
  }, [onUnauthorized]);

  useEffect(() => {
    void reload();
  }, [reload, reloadKey]);

  useEffect(() => onPendingChange(state.queue.length), [state.queue.length, onPendingChange]);
  useEffect(() => {
    setFlags(freshFlags(tx));
    setSheet(null);
  }, [tx]);

  // Los saldos de los botones de persona cambian al clasificar con personas y al deshacer
  const refreshPersons = useCallback(() => {
    api.persons().then(setPersons).catch(() => undefined);
  }, []);
  useEffect(() => {
    if (active) refreshPersons();
  }, [active, refreshPersons]);

  const byId = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories]);
  const gridKind = !income || flags.refund ? "expense" : "income";
  const grid = useMemo(
    () => categories.filter((c) => c.kind === gridKind).sort((a, b) => a.position - b.position),
    [categories, gridKind],
  );

  const hint: Target | null = useMemo(() => {
    if (!tx) return null;
    if (tx.transfer_group || tx.hint?.last_type === "transfer") return { kind: "transfer" };
    const c = tx.hint?.last_category_id ? byId.get(tx.hint.last_category_id) : undefined;
    return c ? { kind: "category", category: c } : null;
  }, [tx, byId]);

  const context: Context = useMemo(() => {
    if (!tx) return { icon: null, text: "" };
    if (tx.rule_amount_mismatch)
      return { icon: null, text: `Tu regla de este concepto es solo para ${eur(tx.rule_amount_mismatch).slice(1)}`, keep: true };
    if (tx.transfer_group) return { icon: MOVIMIENTO_LOOK, text: "Traspaso entre tus cuentas · emparejado" };
    const seen = tx.hint?.seen ?? 0;
    if (seen === 0) return { icon: null, text: "Primera vez aquí" };
    const times = `${seen} ${seen === 1 ? "vez" : "veces"} aquí`;
    if (!hint) return { icon: null, text: times };
    const name = targetLabel(hint) + (tx.hint?.last_is_refund ? " (reembolso)" : "");
    return { icon: targetLook(hint), text: `${times} · la última en ${name}` };
  }, [tx, hint]);

  const undo = useCallback(async () => {
    const last = state.done.at(-1);
    if (!last) return show("No hay nada que deshacer");
    hide();
    try {
      await inflight.current.wait(last.tx.id);
      await api.undo(last.tx.id);
      dispatch({ kind: "undone" });
      refreshPersons();
      if (banner?.txId === last.tx.id) setBanner(null);
      show(`Deshecho: ${last.label}`);
    } catch (e) {
      fail(e);
    }
  }, [state.done, banner, show, hide, fail, refreshPersons]);
  // La píldora se crea antes de que el movimiento recién clasificado esté en `done`: llama siempre al undo actual
  const undoRef = useRef(undo);
  undoRef.current = undo;


  // Un único camino al servidor para la cuadrícula, los botones de persona y Dividir
  const send = useCallback(
    (body: ClassifyBody, label: string) => {
      if (!tx) return;
      const withPersons = Boolean(body.allocations?.length);
      const undoAction = { label: "Deshacer", onClick: () => void undoRef.current() };
      const sent = inflight.current.start(tx.id, () =>
        api
          .classify(tx.id, body)
          .then((res) => {
            if (res.rule_id && res.rule_matches_pending > 0)
              setBanner({ ruleId: res.rule_id, txId: tx.id, value: tx.concept, count: res.rule_matches_pending });
            if (res.alias_learned) show(`${label} · nombre del banco guardado`, undoAction);
            if (withPersons) refreshPersons();
          })
          .catch((e) => {
            dispatch({ kind: "failed", id: tx.id });
            fail(e, "No se ha guardado: ");
          }),
      );
      if (!sent) return; // doble toque: el primero ya va camino del servidor
      dispatch({ kind: "applied", id: tx.id, label });
      setBanner(null);
      setSheet(null);
      show(label, undoAction);
    },
    [tx, show, fail, refreshPersons],
  );

  const payPerson = useCallback(
    (who: Who) => {
      if (!tx) return;
      if (flags.rule) return show("Una regla no puede repartir con personas");
      const amount = Math.abs(Number(tx.amount_eur)).toFixed(2);
      const pretty = eur(tx.amount_eur).slice(1);
      send(personBody(income, who, amount), income ? `${who.name} te pagó ${pretty}` : `Pagaste ${pretty} a ${who.name}`);
    },
    [tx, flags.rule, income, send, show],
  );

  const pick = useCallback(
    (target: Target) => {
      if (!tx) return;
      if (flags.rule && target.kind === "transfer") return show("Una regla no puede marcar Movimiento");
      if (flags.rule && flags.refund) return show("Una regla no puede marcar Reembolso");
      const rule = flags.rule ? { withAmount: flags.ruleAmount } : null;
      const body = categoryBody({ income, target, exceptional: flags.exceptional, refund: flags.refund, rule, keep: [] });
      send(body, pickLabel(target, body, eur(tx.amount_eur).slice(1)));
    },
    [tx, flags, income, show, send],
  );

  const skip = useCallback(() => {
    if (!tx) return;
    dispatch({ kind: "skip" });
    show("Saltado: vuelve al final");
  }, [tx, show]);

  const applyBanner = useCallback(async () => {
    if (!banner) return;
    setBanner(null);
    try {
      const { applied } = await api.applyRulePending(banner.ruleId);
      const still = new Set((await api.pending()).map((t) => t.id));
      dispatch({ kind: "removed", ids: state.queue.filter((t) => !still.has(t.id)).map((t) => t.id) });
      show(`Regla aplicada a ${applied}`);
    } catch (e) {
      fail(e);
    }
  }, [banner, state.queue, show, fail]);

  // Atajos de teclado (decisión 9 del plan): teclas físicas, no dependen del idioma del teclado
  useEffect(() => {
    if (!active || mode !== "card") return;
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey || (e.target as HTMLElement).tagName === "INPUT") return;
      const i = KEYS.indexOf(e.code);
      if (i >= 0 && grid[i]) pick({ kind: "category", category: grid[i] });
      else if (e.code === "KeyM") pick({ kind: "transfer" });
      else if (e.code === "KeyS") skip();
      else if (e.code === "KeyZ") void undo();
      else if (e.code === "KeyE")
        setFlags((f) => (income ? { ...f, refund: !f.refund } : { ...f, exceptional: !f.exceptional }));
      else if (e.code === "KeyR") setFlags((f) => ({ ...f, rule: !f.rule }));
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, mode, grid, income, pick, skip, undo]);

  if (load === "loading" && state.total === 0) return <EmptyState title="Cargando" text="Trayendo tus pendientes" />;
  if (load !== "ok" && load !== "loading")
    return (
      <EmptyState title="No se han podido cargar los pendientes" text={load}>
        <Button onClick={() => void reload()}>Reintentar</Button>
      </EmptyState>
    );

  const pillEl = <Pill pill={pill} onAction={hide} />;

  if (mode === "list")
    return (
      <div className="classify">
        <PendingList
          queue={chronological(state)}
          lastDone={state.done.at(-1)?.label ?? null}
          onUndo={() => void undo()}
          onBack={() => setMode("card")}
          onPick={(id) => {
            dispatch({ kind: "jump", id });
            setMode("card");
          }}
        />
        {pillEl}
      </div>
    );

  if (!tx)
    return (
      <div className="classify">
        <EmptyState title="Todo clasificado" text="Vuelve el domingo que viene">
          {state.done.length > 0 && <Button onClick={() => void undo()}>Deshacer el último</Button>}
        </EmptyState>
        {pillEl}
      </div>
    );

  return (
    <div className="classify">
      <div className="bar">
        <Button variant="ghost" onClick={() => setMode("list")}>
          ← Lista
        </Button>
        <span className="count">
          {position(state)} de {state.total}
        </span>
        <Button variant="ghost" onClick={skip}>
          Saltar ⤼
        </Button>
      </div>
      <TxCard
        tx={tx}
        context={context}
        rule={{
          on: flags.rule,
          concept: tx.concept,
          amount: eur(tx.amount_eur).slice(1),
          withAmount: flags.ruleAmount,
          onAmount: (v) => setFlags((f) => ({ ...f, ruleAmount: v })),
        }}
      />
      {banner && (
        <RuleBanner value={banner.value} count={banner.count} onApply={() => void applyBanner()} onDismiss={() => setBanner(null)} />
      )}
      {tx.person_like && <PeopleRow tx={tx} persons={persons} onPick={(p) => payPerson(p)} onOther={() => setSheet("picker")} />}
      <OptionsRow
        income={income}
        exceptional={flags.exceptional}
        rule={flags.rule}
        onExceptional={(v) => setFlags((f) => ({ ...f, exceptional: v }))}
        onRule={(v) => setFlags((f) => ({ ...f, rule: v, ruleAmount: v && f.ruleAmount }))}
        onSplit={() => {
          const blocked = splitBlocked(flags.rule, income && flags.refund);
          return blocked ? show(blocked) : setSheet("split");
        }}
      />
      <CategoryGrid
        categories={grid}
        hint={flags.refund && !tx.hint?.last_is_refund ? null : hint}
        income={gridKind === "income"}
        refund={income ? { on: flags.refund, onChange: (v) => setFlags((f) => ({ ...f, refund: v })) } : undefined}
        tight={banner !== null}
        onPick={pick}
      />
      {sheet === "picker" && (
        <PersonPicker
          title={income ? "¿Quién te paga?" : "¿A quién pagas?"}
          persons={persons}
          learnFrom={tx.counterparty && !tx.person_hint ? tx.counterparty : null}
          onClose={() => setSheet(null)}
          onPick={payPerson}
        />
      )}
      {sheet === "split" && (
        <SplitSheet
          tx={tx}
          persons={persons}
          categories={categories.filter((c) => c.kind === (income ? "income" : "expense")).sort((a, b) => a.position - b.position)}
          hintCategoryId={hint?.kind === "category" ? hint.category.id : null}
          exceptional={flags.exceptional}
          onClose={() => setSheet(null)}
          onSave={(r) =>
            send(
              {
                type: income ? "income" : "expense",
                category_id: r.categoryId,
                is_exceptional: r.exceptional,
                is_refund: false,
                allocations: r.allocations,
              },
              r.label,
            )
          }
        />
      )}
      {pillEl}
    </div>
  );
}
