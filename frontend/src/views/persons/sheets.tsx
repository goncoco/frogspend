import { useState } from "react";
import { longDay } from "../../format";
import { money, parseAmount, signedMoney, toApi } from "../../money";
import type { Category, CategoryLook, EntryBody, PersonDetail } from "../../types";
import { lookVars, OTROS_LOOK } from "../../ui/categoryColors";
import { Icon } from "../../ui/icons";
import { AmountInput, Button, Segmented, Sheet } from "../../ui/primitives";
import { personTone } from "../classify/people";

export type SheetKind = "settle" | "paid" | "forgive" | "treat" | "rename" | "alias" | "add";

const cents = (s: string) => Math.round(Number(s) * 100);
const toInput = (c: number) => (c ? (c / 100).toFixed(2).replace(".", ",") : "");

/** Lo que la hoja pide a la vista: una acción que puede fallar con el mensaje de la API. */
export type Submit = (run: () => Promise<void>) => Promise<string | null>;

function useSubmit(submit: Submit) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const go = async (run: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    setError(await submit(run));
    setBusy(false);
  };
  return { error, setError, go };
}

/** Dónde irá Perdonar deuda o Me invita: la categoría de lo último, o Otros (por su clave, aunque se renombre). */
function derivedCategory(p: PersonDetail, kind: "owed" | "paid_for_me", categories: Category[]): { name: string; look: CategoryLook } {
  const last = p.timeline.find((i) => i.kind === kind && i.category);
  if (last?.category) return { name: last.category, look: last.category_look ?? OTROS_LOOK };
  const otros = categories.find((c) => c.key === "otros");
  return { name: otros?.name ?? "Otros", look: otros ?? OTROS_LOOK };
}

export function EntrySheet(props: {
  kind: SheetKind;
  person: PersonDetail | null;
  categories: Category[];
  today: Date;
  onEntry: (body: EntryBody) => Promise<void>;
  onRename: (name: string) => Promise<void>;
  onAlias: (alias: string) => Promise<void>;
  onAdd: (name: string, alias: string) => Promise<void>;
  submit: Submit;
  onClose: () => void;
}) {
  const p = props.person;
  const balance = p ? cents(p.balance) : 0;
  const [dir, setDir] = useState<"in" | "out">(balance < 0 ? "out" : "in");
  const [raw, setRaw] = useState(() =>
    props.kind === "forgive" ? toInput(balance) : props.kind === "treat" ? toInput(-balance) : "",
  );
  const [note, setNote] = useState("");
  const [name, setName] = useState(props.kind === "rename" && p ? p.name : "");
  const [alias, setAlias] = useState("");
  const { error, setError, go } = useSubmit(props.submit);
  const today = `hoy, ${longDay(props.today)}`;
  const err = error && <p className="sheet-err">{error}</p>;

  const amount = () => {
    const c = parseAmount(raw);
    if (Number.isNaN(c)) {
      setError("Eso no es un importe");
      return null;
    }
    return c;
  };
  const entry = (body: (c: number) => EntryBody | null) => {
    const c = amount();
    if (c === null) return;
    const b = body(c);
    if (b) void go(() => props.onEntry({ ...b, ...(note.trim() ? { note: note.trim() } : {}) }));
  };
  const noteField = (placeholder: string) => (
    <input className="field" autoComplete="off" placeholder={placeholder} value={note} onChange={(e) => setNote(e.target.value)} />
  );

  if (props.kind === "add")
    return (
      <Sheet title="Añadir persona" label="Añadir persona" onClose={props.onClose}>
        <label className="lbl" htmlFor="add-name">Apodo</label>
        <input id="add-name" className="field" autoComplete="off" placeholder="p. ej. Pablo" value={name} onChange={(e) => setName(e.target.value)} />
        <label className="lbl" htmlFor="add-alias">Nombre en el banco (opcional)</label>
        <input id="add-alias" className="field" autoComplete="off" placeholder="p. ej. Pablo Gil Sanz" value={alias} onChange={(e) => setAlias(e.target.value)} />
        <p className="sheet-note">Con el nombre del banco, sus Bizums te la proponen.</p>
        {err}
        <Button variant="primary" className="btn-block" onClick={() => void go(() => props.onAdd(name, alias))}>
          Añadir
        </Button>
      </Sheet>
    );
  if (!p) return null;

  if (props.kind === "settle")
    return (
      <Sheet title={`Ajustar cuentas con ${p.name}`} label="Ajustar cuentas" onClose={props.onClose}>
        <p className="sheet-note">
          Ahora:{" "}
          {balance === 0 ? "en paz" : <>{balance > 0 ? "te debe" : "le debes"} <b className={personTone(balance)}>{signedMoney(balance, personTone(balance))}</b></>}
        </p>
        <span className="lbl">Queda en</span>
        <Segmented wide options={[["in", `${p.name} te debe`], ["out", "Le debes"]]} value={dir} onChange={setDir} />
        <AmountInput id="settle-amount" label="Importe" big placeholder="0,00" value={raw} onChange={setRaw} />
        {noteField("Nota (opcional), p. ej. en efectivo")}
        <p className="sheet-note">Vacío o 0 es quedar en paz. No crea movimiento del banco y no cambia tu gasto.</p>
        {err}
        <Button variant="primary" className="btn-block" onClick={() => entry((c) => ({ kind: "adjustment", target: toApi(dir === "in" ? c : -c) }))}>
          Ajustar
        </Button>
      </Sheet>
    );

  if (props.kind === "paid")
    return (
      <Sheet title={`${p.name} pagó por ti`} label="Pagó por mí" onClose={props.onClose}>
        <label className="lbl" htmlFor="paid-amount">Lo que pagó por ti</label>
        <AmountInput id="paid-amount" label="Lo que pagó por ti" big value={raw} onChange={setRaw} />
        {noteField("¿Qué pagó? (opcional)")}
        <p className="sheet-note">Sube lo que le debes y cuenta como gasto tuyo, con fecha de {today}.</p>
        {err}
        <span className="lbl">Categoría · toca para guardar</span>
        <div className="grid mini">
          {props.categories.map((c) => (
            <button
              key={c.id}
              type="button"
              className="tile cat"
              style={lookVars(c)}
              onClick={() => entry((n) => (n ? { kind: "paid_for_me", amount: toApi(n), category_id: c.id } : (setError("Pon un importe"), null)))}
            >
              <Icon name={c.icon} size={17} />
              <span>{c.name}</span>
            </button>
          ))}
        </div>
      </Sheet>
    );

  if (props.kind === "forgive" || props.kind === "treat") {
    const forgive = props.kind === "forgive";
    const { name: cat, look } = derivedCategory(p, forgive ? "owed" : "paid_for_me", props.categories);
    return (
      <Sheet title={forgive ? "Perdonar deuda" : `${p.name} te invita`} label={forgive ? "Perdonar deuda" : "Me invita"} onClose={props.onClose}>
        <label className="lbl" htmlFor="ft-amount">
          {forgive ? `${p.name} te debe ${money(balance)}` : `Le debes ${money(balance)}`}
        </label>
        <AmountInput id="ft-amount" label="Importe" big value={raw} onChange={setRaw} />
        <p className="sheet-note where">
          <span className="cat where-icon" style={lookVars(look)}>
            <Icon name={look.icon} size={18} />
          </span>
          <span>
            {forgive ? (
              <>Lo que perdones pasa a ser gasto tuyo en <b className="ink">{cat}</b>, con fecha de {today}. Es la categoría del último gasto que dividiste con {p.name}.</>
            ) : (
              <>Dejas de deberlo y se quita de tu gasto en <b className="ink">{cat}</b>, con fecha de {today}. Es la categoría de lo último que {p.name} pagó por ti.</>
            )}
          </span>
        </p>
        {err}
        <Button
          variant="primary"
          className="btn-block"
          onClick={() => entry((c) => (c ? { kind: forgive ? "forgiven" : "treated", amount: toApi(c) } : (setError("Pon un importe"), null)))}
        >
          {forgive ? "Perdonar" : "Me invita"}
        </Button>
      </Sheet>
    );
  }

  if (props.kind === "rename")
    return (
      <Sheet title="Renombrar" label="Renombrar" onClose={props.onClose}>
        <label className="lbl" htmlFor="rename">Apodo</label>
        <input id="rename" className="field" autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
        <p className="sheet-note">Es como la ves en toda la app. Sus nombres en el banco no cambian.</p>
        {err}
        <Button variant="primary" className="btn-block" onClick={() => void go(() => props.onRename(name))}>
          Guardar
        </Button>
      </Sheet>
    );

  return (
    <Sheet title={`Nombre en el banco de ${p.name}`} label="Nombre en el banco" onClose={props.onClose}>
      <label className="lbl" htmlFor="alias">Tal y como sale en el Bizum o la transferencia</label>
      <input id="alias" className="field" autoComplete="off" placeholder="p. ej. Juan García López" value={alias} onChange={(e) => setAlias(e.target.value)} />
      <p className="sheet-note">Basta con las palabras que siempre aparecen: «Juan García» casa con «JUAN GARCIA LOPEZ».</p>
      {err}
      <Button variant="primary" className="btn-block" onClick={() => void go(() => props.onAlias(alias))}>
        Guardar
      </Button>
    </Sheet>
  );
}
