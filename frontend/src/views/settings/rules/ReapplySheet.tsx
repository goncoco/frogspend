import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../../api";
import { shortDay } from "../../../format";
import type { ReapplyPreview, Rule } from "../../../types";
import { Button, Sheet, Switch } from "../../../ui/primitives";
import { reapplyBreakdown, reapplyNotes, reapplyTitle } from "./rules";

/** Reaplicar (variante A, guía: Hoja Reaplicar): por defecto solo lo que puso una regla. */
export function ReapplySheet(props: {
  rule: Rule;
  onBack: () => void;
  onDone: (bulkId: string, changed: number) => void;
  onUnauthorized: () => void;
}) {
  const { rule, onUnauthorized } = props;
  const [preview, setPreview] = useState<ReapplyPreview | null>(null);
  const [includeManual, setIncludeManual] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .reapplyPreview(rule.id)
      .then(setPreview)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) return onUnauthorized();
        setError(e instanceof Error ? e.message : "Error desconocido");
      });
  }, [rule.id, onUnauthorized]);

  const n = preview ? preview.by_rule + (includeManual ? preview.manual.length : 0) : 0;

  // Un ref y no solo el estado: dos toques en el mismo frame verían `busy` aún a false
  const sending = useRef(false);
  async function go() {
    if (sending.current || n === 0) return;
    sending.current = true;
    setBusy(true);
    try {
      const r = await api.reapply(rule.id, includeManual);
      props.onDone(r.bulk_id, r.changed);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      setError(e instanceof Error ? e.message : "Error desconocido");
      sending.current = false;
      setBusy(false);
    }
  }

  return (
    <Sheet title={`Reaplicar «${rule.concept}»`} label="Reaplicar" onClose={props.onBack} closeLabel="← Volver">
      {!preview && !error && <p className="sheet-note">Mirando qué cambiaría…</p>}
      {preview && (
        <>
          <p className="bigq">{reapplyTitle(preview, includeManual, rule.category)}</p>
          {reapplyBreakdown(preview, includeManual) && <p className="sheet-note">{reapplyBreakdown(preview, includeManual)}</p>}
          {preview.manual.length > 0 && (
            <div className="rbox">
              <div className="rsw">
                <Switch
                  label={`Incluir también ${preview.manual.length} que pusiste tú a mano`}
                  checked={includeManual}
                  onChange={setIncludeManual}
                />
              </div>
              <p className="rsw-detail">
                {preview.manual.map((m) => `${m.category}${m.split ? " (dividido)" : ""} · ${shortDay(m.booked_at)}`).join(" · ")}
              </p>
            </div>
          )}
          {reapplyNotes(preview, rule.category) && <p className="sheet-note">{reapplyNotes(preview, rule.category)}</p>}
        </>
      )}
      {error && (
        <p className="sheet-err" role="alert">
          {error}
        </p>
      )}
      <div className="sheet-actions">
        <Button onClick={props.onBack}>Cancelar</Button>
        <Button variant="primary" disabled={n === 0 || busy} onClick={() => void go()}>
          Cambiar {n}
        </Button>
      </div>
    </Sheet>
  );
}
