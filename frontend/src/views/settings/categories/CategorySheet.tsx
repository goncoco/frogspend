import { useState } from "react";
import { api, ApiError } from "../../../api";
import type { CategoryLook, ManagedCategory } from "../../../types";
import { COLORS, lookVars } from "../../../ui/categoryColors";
import { CATEGORY_ICONS, Icon } from "../../../ui/icons";
import { Button, Segmented, Sheet, Switch } from "../../../ui/primitives";
import { destNote, destQuestion, inUse, sameColor, saveMessage, usageLine } from "./categories";

type Kind = "expense" | "income";
export const MAX_EXPENSE = 12;

/** Lo que vuelve al guardar: la píldora y, si se desactivó, la operación en bloque que deshace Deshacer. */
export type Saved = { message: string; bulkId?: string };

const clean = (s: string) => s.trim().replace(/\s+/g, " ");
const defaultIcon = (kind: Kind) => (kind === "income" ? "otros-ingresos" : "otros");

/** Una casilla como la de Clasificar, a su tamaño real. */
function Tile(props: { look: CategoryLook; name: string; extra?: string; disabled?: boolean; onClick?: () => void }) {
  return (
    <button
      type="button"
      className={`tile cat${props.extra ?? ""}`}
      style={lookVars(props.look)}
      aria-disabled={props.disabled || undefined}
      onClick={props.disabled ? undefined : props.onClick}
    >
      <Icon name={props.look.icon} />
      <span>{props.name}</span>
    </button>
  );
}

/** La hoja de una categoría (guía: Hoja de categoría, Color e icono, ¿A dónde pasan?). Con `category` null es «Nueva categoría». */
export function CategorySheet(props: {
  category: ManagedCategory | null;
  all: ManagedCategory[];
  onClose: () => void;
  onSaved: (s: Saved) => void;
  onUnauthorized: () => void;
}) {
  const c = props.category;
  const [view, setView] = useState<"form" | "look" | "dest">("form");
  const [kind, setKind] = useState<Kind>(c?.kind ?? "expense");
  const [name, setName] = useState(c?.name ?? "");
  const [color, setColor] = useState(c?.color ?? "gris");
  const [icon, setIcon] = useState(c?.icon ?? "otros");
  const [active, setActive] = useState(c?.active ?? true);
  const [dest, setDest] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const look = { color, icon };
  const activeOf = (k: Kind) => props.all.filter((x) => x.kind === k && x.active).sort((a, b) => a.position - b.position);
  const full = kind === "expense" && activeOf("expense").length >= MAX_EXPENSE;
  const otros = props.all.find((x) => x.key === (kind === "income" ? "otros-ingresos" : "otros"));
  const lookChanges = c ? { ...(color !== c.color && { color }), ...(icon !== c.icon && { icon }) } : {};
  const nameChange = c && clean(name) !== c.name ? { name: clean(name) } : {};

  function fail(e: unknown) {
    if (e instanceof ApiError && e.status === 401) return props.onUnauthorized();
    setError(e instanceof Error ? e.message : "Error desconocido");
  }

  async function run(fn: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  }

  function save() {
    if (!clean(name)) return setError("Ponle un nombre");
    if (!c)
      return run(async () => {
        await api.createCategory({ name: clean(name), kind, color, icon });
        props.onSaved({ message: `${clean(name)} creada` });
      });
    const deactivate = c.active && !active;
    const activate = !c.active && active;
    if (!deactivate && !activate && !Object.keys({ ...nameChange, ...lookChanges }).length) return props.onSaved({ message: "Sin cambios" });
    if (deactivate && inUse(c)) return setView("dest");
    return run(async () => {
      if (deactivate) {
        const r = await api.deactivateCategory(c.id, null, { ...nameChange, ...lookChanges });
        props.onSaved({ message: `${clean(name)} desactivada`, bulkId: r.bulk_id });
        return;
      }
      await api.patchCategory(c.id, { ...nameChange, ...lookChanges, ...(activate && { active: true as const }) });
      props.onSaved({ message: saveMessage({ oldName: c.name, name: clean(name), activated: activate }) });
    });
  }

  function deactivateTo() {
    const target = props.all.find((x) => x.id === dest);
    if (!c || !target) return;
    void run(async () => {
      const r = await api.deactivateCategory(c.id, target.id, { ...nameChange, ...lookChanges });
      const what = r.movements ? `${r.movements} a ${target.name}` : `todo a ${target.name}`;
      props.onSaved({ message: `${clean(name)} desactivada · ${what}`, bulkId: r.bulk_id });
    });
  }

  const err = error && (
    <p className="sheet-err" role="alert">
      {error}
    </p>
  );

  if (view === "look") {
    const same = props.all.filter((x) => x.active && x.kind === kind && x.id !== c?.id && x.color === color).map((x) => x.name);
    return (
      <Sheet title="Color e icono" label="Color e icono" onClose={() => setView("form")} closeLabel="← Volver">
        <div className="cprev">
          <Tile look={look} name={clean(name) || "Nombre"} />
        </div>
        <span className="lbl">Color</span>
        <div className="swatches">
          {COLORS.map((col) => (
            <button
              key={col.id}
              type="button"
              className="swatch cat"
              style={lookVars({ color: col.id, icon })}
              aria-label={col.name}
              aria-pressed={col.id === color}
              onClick={() => setColor(col.id)}
            />
          ))}
        </div>
        <p className="sheet-note">{sameColor(color, same)}</p>
        <span className="lbl">Icono</span>
        <div className="icons cat" style={lookVars(look)}>
          {CATEGORY_ICONS.map((i) => (
            <button key={i} type="button" className="icn" aria-label={i} aria-pressed={i === icon} onClick={() => setIcon(i)}>
              <Icon name={i} size={22} />
            </button>
          ))}
        </div>
        <Button variant="primary" className="btn-block" onClick={() => setView("form")}>
          Listo
        </Button>
      </Sheet>
    );
  }

  if (view === "dest" && c) {
    const target = props.all.find((x) => x.id === dest);
    const note = destNote(c);
    return (
      <Sheet title={c.name} label={`Desactivar ${c.name}`} onClose={() => setView("form")} closeLabel="← Volver">
        <p className="bigq">{destQuestion(c)}</p>
        <span className="lbl">{c.kind === "expense" ? "Gastos" : "Ingresos"}</span>
        <div className="grid mini">
          {activeOf(c.kind).map((x) => (
            <Tile key={x.id} look={x} name={x.name} extra={x.id === dest ? " hint" : ""} disabled={x.id === c.id} onClick={() => setDest(x.id)} />
          ))}
        </div>
        {note && <p className="sheet-note">{note}</p>}
        {err}
        <Button variant="primary" className="btn-block" disabled={!target || busy} onClick={deactivateTo}>
          {target ? `Desactivar y pasar a ${target.name}` : "Elige a dónde pasan"}
        </Button>
      </Sheet>
    );
  }

  return (
    <Sheet title={c ? c.name : "Nueva categoría"} label={c ? c.name : "Nueva categoría"} onClose={props.onClose}>
      {!c && (
        <Segmented
          wide
          options={[
            ["expense", "Gasto"],
            ["income", "Ingreso"],
          ]}
          value={kind}
          onChange={(k) => {
            if (icon === defaultIcon(kind)) setIcon(defaultIcon(k));
            setKind(k);
            setError(null);
          }}
        />
      )}
      <label className="lbl" htmlFor="cat-name">
        Nombre
      </label>
      <input
        id="cat-name"
        className="field"
        value={name}
        maxLength={20}
        autoComplete="off"
        placeholder={c ? undefined : "Por ejemplo, Mascotas"}
        onChange={(e) => {
          setName(e.target.value);
          if (error) setError(null);
        }}
      />
      <span className="lbl">Así se ve en Clasificar</span>
      <div className="cprev">
        <Tile look={look} name={clean(name) || "Nombre"} />
        <Button variant="ghost" className="cprev-btn" onClick={() => setView("look")}>
          Color e icono
        </Button>
      </div>
      {c ? (
        <>
          <p className="uses">{usageLine(c, false)}</p>
          <div className="rbox">
            {c.key === "otros" ? (
              <p className="lock">Otros no se puede desactivar: ahí van Perdonar deuda y Me invita cuando su categoría no está.</p>
            ) : (
              <>
                <div className="rsw">
                  <Switch label="Activa" checked={active} onChange={(v) => (setActive(v), setError(null))} />
                </div>
                {!active && c.active && inUse(c) && <span className="rsw-detail">Al guardar eliges a dónde pasa lo suyo</span>}
                {active && !c.active && <span className="rsw-detail">Lo que pasó a otra categoría se queda allí</span>}
              </>
            )}
          </div>
        </>
      ) : (
        <p className="sheet-note">Va la última, justo antes de {otros?.name ?? (kind === "income" ? "Otros ingresos" : "Otros")}.</p>
      )}
      {!c && full ? (
        <p className="sheet-err" role="alert">
          Ya tienes {MAX_EXPENSE} de gasto. Desactiva una para añadir otra.
        </p>
      ) : (
        err
      )}
      <Button variant="primary" className="btn-block" disabled={(!c && full) || busy} onClick={() => void save()}>
        Guardar
      </Button>
    </Sheet>
  );
}
