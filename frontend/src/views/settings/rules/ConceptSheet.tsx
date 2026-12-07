import { useEffect, useState, type CSSProperties } from "react";
import { api, ApiError } from "../../../api";
import type { ConceptRow } from "../../../types";
import { categoryVars, OTROS_LOOK } from "../../../ui/categoryColors";
import { Icon } from "../../../ui/icons";

/** Elegir concepto (guía: Elegir concepto): buscador y los conceptos de tus movimientos.
 * El concepto nunca se escribe a mano, así que no hay errores de tecleo. Va dentro de la hoja de regla. */
export function ConceptPicker(props: { onPick: (row: ConceptRow) => void; onUnauthorized: () => void }) {
  const { onUnauthorized } = props;
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<ConceptRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    const timer = setTimeout(() => {
      api
        .ruleConcepts(q)
        .then((r) => live && (setRows(r), setError(null)))
        .catch((e) => {
          if (e instanceof ApiError && e.status === 401) return onUnauthorized();
          if (live) setError(e instanceof Error ? e.message : "Error desconocido");
        });
    }, 200);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [q, onUnauthorized]);

  return (
    <>
      <input
        className="field"
        type="search"
        placeholder="Buscar en tus movimientos"
        aria-label="Buscar un concepto"
        autoComplete="off"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      {error && <p className="sheet-err">{error}</p>}
      {rows && rows.length === 0 && <p className="sheet-note">Ningún movimiento tiene ese concepto.</p>}
      <div className="picker-list">
        {rows?.map((r) => (
          <button key={r.concept} type="button" className="picker-row" onClick={() => props.onPick(r)}>
            <span className="picker-icon cat" style={categoryVars((r.last_category_look ?? OTROS_LOOK).color) as CSSProperties}>
              <Icon name={(r.last_category_look ?? OTROS_LOOK).icon} />
            </span>
            <span className="picker-name">{r.concept}</span>
            <span className="picker-sub">
              {r.has_rule ? "ya tiene regla" : `${r.count} ${r.count === 1 ? "vez" : "veces"}${r.last_category ? ` · la última en ${r.last_category}` : ""}`}
            </span>
          </button>
        ))}
      </div>
    </>
  );
}
