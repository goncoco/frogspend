import { useEffect, useState, type CSSProperties } from "react";
import { api, ApiError } from "../../../api";
import type { Category, ConceptRow, Rule } from "../../../types";
import { CategoryMiniGrid } from "../../../ui/CategoryMiniGrid";
import { categoryVars } from "../../../ui/categoryColors";
import { Icon } from "../../../ui/icons";
import { AmountInput, Button, Sheet, Switch } from "../../../ui/primitives";
import { ConceptPicker } from "./ConceptSheet";
import { fromApiAmount, toApiAmount } from "./rules";

type Kind = "expense" | "income";

/** La hoja de una regla (guía: Hoja de regla). Con `rule` null es «Nueva regla» y empieza eligiendo el concepto. */
export function RuleSheet(props: {
  rule: Rule | null;
  categories: Category[];
  onClose: () => void;
  onSaved: (message: string) => void;
  onReapply: (rule: Rule) => void;
  onUnauthorized: () => void;
}) {
  const saved = props.rule;
  const { onUnauthorized } = props;
  const savedKind = saved ? props.categories.find((c) => c.id === saved.category_id)?.kind ?? null : null;
  const [view, setView] = useState<"form" | "concept" | "category">(saved ? "form" : "concept");
  const [concept, setConcept] = useState(saved?.concept ?? "");
  const [kind, setKind] = useState<Kind | null>(savedKind);
  const [categoryId, setCategoryId] = useState<string | null>(saved?.category_id ?? null);
  const [amountOn, setAmountOn] = useState(saved?.amount != null);
  const [amount, setAmount] = useState(saved?.amount ? fromApiAmount(saved.amount) : "");
  const [usual, setUsual] = useState<string | null>(null); // el importe más frecuente del concepto elegido
  const [active, setActive] = useState(saved?.active ?? true);
  const [fits, setFits] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const category = props.categories.find((c) => c.id === categoryId) ?? null;
  const apiAmount = amountOn ? toApiAmount(amount) : null;
  const dirty =
    saved !== null &&
    (saved.concept !== concept || saved.category_id !== categoryId || saved.active !== active || (saved.amount ?? null) !== apiAmount);

  // «Encaja con N movimientos que ya tienes», con una espera para no preguntar a cada tecla
  useEffect(() => {
    const signCategory = category ?? props.categories.find((c) => c.kind === kind);
    if (!concept || !signCategory || (amountOn && !apiAmount)) return setFits(null);
    let live = true;
    const timer = setTimeout(() => {
      api
        .ruleFits(concept, signCategory.id, apiAmount)
        .then((r) => live && setFits(r.count))
        .catch((e) => e instanceof ApiError && e.status === 401 && onUnauthorized());
    }, 300);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [concept, category, kind, amountOn, apiAmount, props.categories, onUnauthorized]);

  function pickConcept(row: ConceptRow) {
    setConcept(row.concept);
    setUsual(fromApiAmount(row.amount));
    if (amountOn) setAmount(fromApiAmount(row.amount));
    if (row.kind !== kind) setCategoryId(null);
    setKind(row.kind);
    setError(null);
    setView("form");
  }

  async function save() {
    if (!concept) return setError("Elige un concepto");
    if (!categoryId) return setError("Elige a qué categoría va");
    if (amountOn && !apiAmount) return setError("El importe va en positivo, con céntimos como mucho");
    if (busy) return;
    setBusy(true);
    try {
      if (saved) {
        await api.patchRule(saved.id, { concept, amount: apiAmount, category_id: categoryId, active });
        props.onSaved("Regla guardada · vale para lo que entre");
      } else {
        await api.createRule({ concept, amount: apiAmount, category_id: categoryId });
        props.onSaved("Regla creada");
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      setError(e instanceof Error ? e.message : "Error desconocido");
    } finally {
      setBusy(false);
    }
  }

  if (view === "concept")
    return (
      <Sheet
        title="¿Qué concepto?"
        label="Elegir concepto"
        onClose={saved || concept ? () => setView("form") : props.onClose}
        closeLabel={saved || concept ? "← Volver" : "Cerrar"}
      >
        <ConceptPicker onPick={pickConcept} onUnauthorized={onUnauthorized} />
      </Sheet>
    );

  if (view === "category")
    return (
      <Sheet title="¿A qué categoría va?" label="Elegir categoría" onClose={() => setView("form")} closeLabel="← Volver">
        <span className="lbl">{kind === "income" ? "Ingresos" : "Gastos"}</span>
        <CategoryMiniGrid
          categories={props.categories.filter((c) => c.kind === (kind ?? "expense"))}
          selected={categoryId}
          onPick={(c) => {
            setCategoryId(c.id);
            setError(null);
            setView("form");
          }}
        />
      </Sheet>
    );

  return (
    <Sheet title={saved ? "Regla" : "Nueva regla"} label={saved ? "Regla" : "Nueva regla"} onClose={props.onClose}>
      <span className="lbl">Si el concepto es</span>
      <div className="pick">
        <b>«{concept}»</b>
        <Button variant="ghost" onClick={() => setView("concept")}>
          Cambiar
        </Button>
      </div>
      <div className="rbox">
        <div className="rsw">
          <Switch
            label="Solo si el importe es"
            checked={amountOn}
            onChange={(v) => {
              setAmountOn(v);
              if (v && !amount && usual) setAmount(usual);
            }}
          />
          {amountOn && <AmountInput id="rule-amount" label="Importe de la regla" value={amount} onChange={setAmount} />}
        </div>
      </div>
      {amountOn && <p className="sheet-note">Si cambia el precio, la regla deja de saltar y lo ves en Clasificar.</p>}
      <span className="lbl">va a</span>
      {category ? (
        <div className="pick cat" style={categoryVars(category.color) as CSSProperties}>
          <Icon name={category.icon} />
          <b>{category.name}</b>
          <Button variant="ghost" onClick={() => setView("category")}>
            Cambiar
          </Button>
        </div>
      ) : (
        <Button className="btn-block" onClick={() => setView("category")}>
          Elegir categoría
        </Button>
      )}
      {saved && <Switch label="Activa" checked={active} onChange={setActive} />}
      <p className="sheet-note">
        {fits !== null && `Encaja con ${fits} ${fits === 1 ? "movimiento" : "movimientos"} que ya tienes. `}
        Los cambios valen para lo que entre a partir de ahora.
      </p>
      {error && (
        <p className="sheet-err" role="alert">
          {error}
        </p>
      )}
      <Button variant="primary" className="btn-block" onClick={() => void save()}>
        Guardar
      </Button>
      {saved && (
        <>
          <Button className="btn-block" disabled={dirty || !saved.active} onClick={() => props.onReapply(saved)}>
            Reaplicar a lo ya clasificado
          </Button>
          {dirty ? (
            <p className="sheet-note">Guarda antes de reaplicar.</p>
          ) : (
            !saved.active && <p className="sheet-note">Actívala para reaplicarla.</p>
          )}
        </>
      )}
    </Sheet>
  );
}
