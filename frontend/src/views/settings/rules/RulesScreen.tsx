import { useCallback, useEffect, useState, type CSSProperties } from "react";
import { api, ApiError } from "../../../api";
import type { Category, Rule } from "../../../types";
import { categoryVars } from "../../../ui/categoryColors";
import { Icon } from "../../../ui/icons";
import { Button, EmptyState, Pill, usePill } from "../../../ui/primitives";
import { ReapplySheet } from "./ReapplySheet";
import { RuleSheet } from "./RuleSheet";
import { ruleLine, undoText } from "./rules";

type Open = { kind: "rule"; rule: Rule | null } | { kind: "reapply"; rule: Rule } | null;

/** Ajustes › Reglas (guía: Lista de Reglas): las activas por categoría y, al final, las desactivadas. */
export function RulesScreen(props: { onBack: () => void; onUnauthorized: () => void }) {
  const { onUnauthorized } = props;
  const [rules, setRules] = useState<Rule[] | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<Open>(null);
  const { pill, show, hide } = usePill();

  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      show(e instanceof Error ? e.message : "Error desconocido");
    },
    [onUnauthorized, show],
  );

  const load = useCallback(() => {
    Promise.all([api.rules(), api.categories()])
      .then(([r, c]) => {
        setRules(r);
        setCategories(c);
        setError(null);
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) return onUnauthorized();
        setError(e instanceof Error ? e.message : "Error desconocido");
      });
  }, [onUnauthorized]);
  useEffect(load, [load]);

  const undoBulk = useCallback(
    async (bulkId: string) => {
      hide();
      try {
        const r = await api.undoBulk(bulkId);
        load();
        show(undoText(r.undone, r.skipped));
      } catch (e) {
        fail(e);
      }
    },
    [hide, load, show, fail],
  );

  const row = (r: Rule) => (
    <button key={r.id} type="button" className={`lrow${r.active ? "" : " off"}`} onClick={() => setOpen({ kind: "rule", rule: r })}>
      <span className="cat rule-icon" style={categoryVars(r.category_look.color) as CSSProperties}>
        <Icon name={r.category_look.icon} />
      </span>
      <span className="lm">
        <b>{r.exact ? `«${r.concept}»` : `contiene «${r.concept}»`}</b>
        <small>{ruleLine(r)}</small>
      </span>
      <span className="chev">›</span>
    </button>
  );

  const on = rules?.filter((r) => r.active) ?? [];
  const off = rules?.filter((r) => !r.active) ?? [];

  return (
    <div className="settings">
      <div className="bar">
        <Button variant="ghost" onClick={props.onBack}>
          ← Ajustes
        </Button>
      </div>
      <div className="settings-scroll">
        <div className="settings-page">
          <div className="phead">
            <h1>Reglas</h1>
            <Button round onClick={() => setOpen({ kind: "rule", rule: null })}>
              + Nueva
            </Button>
          </div>
          <p className="snote">Una regla clasifica sola lo que entra con ese concepto exacto. Nunca divide ni marca Excepcional.</p>
          {error && (
            <EmptyState title="No se han podido cargar las reglas" text={error}>
              <Button onClick={load}>Reintentar</Button>
            </EmptyState>
          )}
          {rules && rules.length === 0 && (
            <p className="snote">Aún no tienes reglas. Créalas en Clasificar con «Crear regla» o con «+ Nueva».</p>
          )}
          {on.length > 0 && <div className="plist">{on.map(row)}</div>}
          {off.length > 0 && (
            <>
              <div className="sect">Desactivadas</div>
              <div className="plist">{off.map(row)}</div>
            </>
          )}
        </div>
      </div>
      {open?.kind === "rule" && (
        <RuleSheet
          rule={open.rule}
          categories={categories}
          onClose={() => setOpen(null)}
          onSaved={(message) => {
            setOpen(null);
            load();
            show(message);
          }}
          onReapply={(rule) => setOpen({ kind: "reapply", rule })}
          onUnauthorized={onUnauthorized}
        />
      )}
      {open?.kind === "reapply" && (
        <ReapplySheet
          rule={open.rule}
          onBack={() => setOpen({ kind: "rule", rule: open.rule })}
          onDone={(bulkId, changed) => {
            setOpen(null);
            load();
            show(`${changed} ${changed === 1 ? "pasado" : "pasados"} a ${open.rule.category}`, {
              label: "Deshacer",
              onClick: () => void undoBulk(bulkId),
            });
          }}
          onUnauthorized={onUnauthorized}
        />
      )}
      <Pill pill={pill} onAction={hide} />
    </div>
  );
}
