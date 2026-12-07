import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../../../api";
import type { ManagedCategory } from "../../../types";
import { lookVars } from "../../../ui/categoryColors";
import { Icon } from "../../../ui/icons";
import { Button, EmptyState, Pill, usePill } from "../../../ui/primitives";
import { undoText } from "../rules/rules";
import { usageLine } from "./categories";
import { CategorySheet, MAX_EXPENSE, type Saved } from "./CategorySheet";

/** Ajustes › Categorías (guía: Lista de Categorías): las casillas de Clasificar, y al final las desactivadas. */
export function CategoriesScreen(props: { onBack: () => void; onChanged: () => void; onUnauthorized: () => void }) {
  const { onUnauthorized, onChanged } = props;
  const [all, setAll] = useState<ManagedCategory[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<{ category: ManagedCategory | null } | null>(null);
  const { pill, show, hide } = usePill();

  const load = useCallback(() => {
    api
      .manageCategories()
      .then((cs) => {
        setAll(cs);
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
        onChanged();
        show(undoText(r.undone, r.skipped));
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return onUnauthorized();
        show(e instanceof Error ? e.message : "Error desconocido");
      }
    },
    [hide, load, onChanged, onUnauthorized, show],
  );

  function saved(s: Saved) {
    setOpen(null);
    load();
    if (s.message !== "Sin cambios") onChanged();
    const bulkId = s.bulkId;
    show(s.message, bulkId ? { label: "Deshacer", onClick: () => void undoBulk(bulkId) } : undefined);
  }

  const row = (c: ManagedCategory) => (
    <button key={c.id} type="button" className={`lrow${c.active ? "" : " off"}`} onClick={() => setOpen({ category: c })}>
      <span className="cat rule-icon" style={lookVars(c)}>
        <Icon name={c.icon} />
      </span>
      <span className="lm">
        <b>{c.name}</b>
        <small>{c.active ? usageLine(c, true) : "Desactivada"}</small>
      </span>
      <span className="chev">›</span>
    </button>
  );

  const of = (kind: ManagedCategory["kind"]) => (all ?? []).filter((c) => c.kind === kind && c.active);
  const off = (all ?? []).filter((c) => !c.active);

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
            <h1>Categorías</h1>
            <Button round onClick={() => setOpen({ category: null })}>
              + Nueva
            </Button>
          </div>
          <p className="snote">Son las casillas de Clasificar. Como mucho {MAX_EXPENSE} de gasto, para que quepan sin scroll.</p>
          {error && (
            <EmptyState title="No se han podido cargar las categorías" text={error}>
              <Button onClick={load}>Reintentar</Button>
            </EmptyState>
          )}
          {all && (
            <>
              <div className="sect">
                Gastos · {of("expense").length} de {MAX_EXPENSE}
              </div>
              <div className="plist">{of("expense").map(row)}</div>
              <div className="sect">Ingresos</div>
              <div className="plist">{of("income").map(row)}</div>
              {off.length > 0 && (
                <>
                  <div className="sect">Desactivadas</div>
                  <div className="plist">{off.map(row)}</div>
                </>
              )}
            </>
          )}
        </div>
      </div>
      {open && all && (
        <CategorySheet category={open.category} all={all} onClose={() => setOpen(null)} onSaved={saved} onUnauthorized={onUnauthorized} />
      )}
      <Pill pill={pill} onAction={hide} />
    </div>
  );
}
