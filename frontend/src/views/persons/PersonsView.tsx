import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../../api";
import { shortDay } from "../../format";
import { money, signedMoney } from "../../money";
import type { Category, EntryBody, Person, PersonDetail, TimelineItem } from "../../types";
import { Icon } from "../../ui/icons";
import { Button, EmptyState, Initial, Pill, usePill } from "../../ui/primitives";
import { personTone } from "../classify/people";
import { PersonTotals } from "./PersonTotals";
import { EntrySheet, type SheetKind } from "./sheets";
import "./persons.css";

const cents = (s: string) => Math.round(Number(s) * 100);
// Saldo de cada persona desde su punto de vista: verde si le debes, rojo si te debe
const tone = personTone;

const KIND_TEXT: Record<TimelineItem["kind"], (i: TimelineItem) => string> = {
  owed: () => "te debe",
  invited: () => "le invitaste",
  person_payment: (i) => (cents(i.amount) < 0 ? "te pagó" : "le pagaste"),
  adjustment: () => "cuentas ajustadas",
  paid_for_me: () => "pagó por ti",
  forgiven: () => "le perdonaste",
  treated: () => "te invitó",
};

export default function PersonsView(props: { active: boolean; onUnauthorized: () => void }) {
  const { active, onUnauthorized } = props;
  const [list, setList] = useState<Person[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [detail, setDetail] = useState<PersonDetail | null>(null);
  const [sheet, setSheet] = useState<SheetKind | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const { pill, show, hide } = usePill();

  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      show(e instanceof Error ? e.message : "Error desconocido");
    },
    [onUnauthorized, show],
  );

  const reload = useCallback(async () => {
    try {
      const [ps, cats] = await Promise.all([api.persons(), api.categories()]);
      setList(ps);
      setCategories(cats.filter((c) => c.kind === "expense").sort((a, b) => a.position - b.position));
      setError(null);
      if (openId) setDetail(await api.person(openId));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      setError(e instanceof Error ? e.message : "Error desconocido");
    }
  }, [openId, onUnauthorized]);

  useEffect(() => {
    if (active) void reload();
  }, [active, reload]);

  useEffect(() => {
    if (!openId) setDetail(null);
  }, [openId]);

  /** Acción de una hoja: si la API la rechaza, el mensaje vuelve a la hoja. */
  const submit = useCallback(
    async (run: () => Promise<void>) => {
      try {
        await run();
        setSheet(null);
        await reload();
        return null;
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          onUnauthorized();
          return null;
        }
        return e instanceof Error ? e.message : "Error desconocido";
      }
    },
    [reload, onUnauthorized],
  );

  const undoable = (message: string, undo: () => Promise<unknown>) =>
    show(message, {
      label: "Deshacer",
      onClick: () =>
        void undo()
          .then(() => reload())
          .catch(fail),
    });

  const onEntry = async (body: EntryBody) => {
    if (!detail) return;
    const res = await api.addEntry(detail.id, body);
    const after = cents(res.balance);
    const name = detail.name;
    const text: Record<EntryBody["kind"], string> = {
      adjustment: after === 0 ? `En paz con ${name}` : after > 0 ? `Ahora ${name} te debe ${money(after)}` : `Ahora le debes ${money(after)} a ${name}`,
      paid_for_me: `${name} pagó ${money(cents(body.amount ?? "0"))} por ti · ${res.category}`,
      forgiven: `Perdonado: ${money(cents(body.amount ?? "0"))} de ${name} a ${res.category}`,
      treated: `${name} te invita: −${money(cents(body.amount ?? "0"))} en ${res.category}`,
    };
    undoable(text[body.kind], () => api.undoEntry(res.entry_id));
  };
  const onRename = async (name: string) => {
    if (!detail) return;
    const from = detail.name;
    const res = await api.renamePerson(detail.id, name);
    undoable(`Ahora se llama ${res.name}`, () => api.renamePerson(detail.id, from));
  };
  const onAlias = async (alias: string) => {
    if (!detail) return;
    const res = await api.addAlias(detail.id, alias);
    undoable(`«${res.alias}» guardado para ${detail.name}`, () => api.removeAlias(detail.id, res.id));
  };
  const removeAlias = async (aliasId: string, alias: string) => {
    if (!detail) return;
    try {
      await api.removeAlias(detail.id, aliasId);
      await reload();
      undoable(`Quitado «${alias}»`, () => api.addAlias(detail.id, alias));
    } catch (e) {
      fail(e);
    }
  };
  const onAdd = async (name: string, alias: string) => {
    const res = await api.createPerson(name, alias.trim() || undefined);
    setOpenId(res.id);
    show(`${res.name} añadida a Personas`);
  };

  const pillEl = <Pill pill={pill} onAction={hide} />;
  const sheetEl = sheet && (
    <EntrySheet
      key={sheet}
      kind={sheet}
      person={sheet === "add" ? null : detail}
      categories={categories}
      today={new Date()}
      onEntry={onEntry}
      onRename={onRename}
      onAlias={onAlias}
      onAdd={onAdd}
      submit={submit}
      onClose={() => setSheet(null)}
    />
  );

  if (error && !list)
    return (
      <EmptyState title="No se han podido cargar las personas" text={error}>
        <Button onClick={() => void reload()}>Reintentar</Button>
      </EmptyState>
    );
  if (!list) return <EmptyState title="Cargando" text="Trayendo a tus personas" />;

  if (openId && detail) {
    const b = cents(detail.balance);
    return (
      <div className="persons">
        <div className="bar">
          <Button variant="ghost" onClick={() => setOpenId(null)}>
            ← Personas
          </Button>
          <Button variant="ghost" onClick={() => setSheet("rename")}>
            Renombrar
          </Button>
        </div>
        <div className="persons-scroll">
          <div className="persons-page">
            <div className="who">
              <Initial name={detail.name} large />
              <h1>{detail.name}</h1>
            </div>
            <div className="balance">
              <span className="lbl">{b === 0 ? "Saldo" : b > 0 ? "Te debe" : "Le debes"}</span>
              {b === 0 ? <span className="peace">En paz</span> : <span className={`big ${tone(b)}`}>{signedMoney(b, tone(b))}</span>}
            </div>
            <div className="acts">
              <Button className="adjust" onClick={() => setSheet("settle")}>
                <Icon name="ajustar" size={20} />
                Ajustar cuentas
              </Button>
              <Button className={b === 0 ? "span2" : ""} onClick={() => setSheet("paid")}>
                Pagó por mí
              </Button>
              {b > 0 && <Button onClick={() => setSheet("forgive")}>Perdonar deuda</Button>}
              {b < 0 && <Button onClick={() => setSheet("treat")}>Me invita</Button>}
            </div>
            <section>
              <h2>Le has invitado</h2>
              <div className="stats">
                <div className="stat">
                  <b>{money(cents(detail.invited.month))}</b>
                  <small>este mes</small>
                </div>
                <div className="stat">
                  <b>{money(cents(detail.invited.year))}</b>
                  <small>este año</small>
                </div>
                <div className="stat">
                  <b>{money(cents(detail.invited.total))}</b>
                  <small>total</small>
                </div>
              </div>
            </section>
            <section>
              <h2>Nombres en el banco</h2>
              <div className="plist">
                {detail.aliases.length ? (
                  detail.aliases.map((a) => (
                    <div className="mrow" key={a.id}>
                      <span className="mm">
                        <b>{a.alias}</b>
                      </span>
                      <button type="button" className="split-remove" aria-label={`Quitar ${a.alias}`} onClick={() => void removeAlias(a.id, a.alias)}>
                        ×
                      </button>
                    </div>
                  ))
                ) : (
                  <div className="mrow">
                    <span className="mm">
                      <small>Ninguno todavía. Sin él, sus Bizums no te la proponen.</small>
                    </span>
                  </div>
                )}
                <button type="button" className="lrow" onClick={() => setSheet("alias")}>
                  <Initial name="+" plus />
                  <span className="lm">
                    <b className="accent">Añadir nombre del banco</b>
                  </span>
                </button>
              </div>
            </section>
            <section>
              <h2>Movimientos</h2>
              <div className="plist">
                {detail.timeline.length ? (
                  detail.timeline.map((i, n) => (
                    <div className="mrow" key={`${i.entry_id ?? i.transaction_id}-${i.kind}-${n}`}>
                      <span className="md">{shortDay(i.date)}</span>
                      <span className="mm">
                        <b>{i.label}</b>
                        <small>
                          {KIND_TEXT[i.kind](i)}
                          {i.category && ["paid_for_me", "forgiven", "treated"].includes(i.kind) ? ` · ${i.category}` : ""}
                        </small>
                      </span>
                      <span className={`mv${i.kind === "invited" || i.kind === "adjustment" ? " soft" : ""}`}>{money(cents(i.amount))}</span>
                    </div>
                  ))
                ) : (
                  <div className="mrow">
                    <span className="mm">
                      <small>Sin movimientos</small>
                    </span>
                  </div>
                )}
              </div>
            </section>
          </div>
        </div>
        {sheetEl}
        {pillEl}
      </div>
    );
  }

  const owe = list.filter((p) => cents(p.balance) !== 0).sort((a, b) => cents(b.balance) - cents(a.balance));
  const peace = list.filter((p) => cents(p.balance) === 0).sort((a, b) => a.name.localeCompare(b.name, "es"));
  const row = (p: Person) => {
    const b = cents(p.balance);
    return (
      <button key={p.id} type="button" className="lrow" onClick={() => setOpenId(p.id)}>
        <Initial name={p.name} />
        <span className="lm">
          <b>{p.name}</b>
          <small>{p.last ? `${p.last.label} · ${shortDay(p.last.date)}` : "Sin movimientos"}</small>
        </span>
        {b === 0 ? (
          <span className="lv peace-text">en paz</span>
        ) : (
          <span className="lv">
            <b className={tone(b)}>{signedMoney(b, tone(b))}</b>
          </span>
        )}
      </button>
    );
  };

  return (
    <div className="persons">
      <div className="persons-scroll">
        <div className="persons-page">
          <div className="phead">
            <h1>Personas</h1>
            <Button round onClick={() => setSheet("add")}>
              + Añadir
            </Button>
          </div>
          <PersonTotals list={list} />
          {owe.length > 0 && <div className="plist">{owe.map(row)}</div>}
          {peace.length > 0 && (
            <>
              <p className="sect">En paz</p>
              <div className="plist">{peace.map(row)}</div>
            </>
          )}
          {list.length === 0 && <p className="sheet-note">Aún no hay nadie. Añade a alguien o divide un gasto.</p>}
        </div>
      </div>
      {sheetEl}
      {pillEl}
    </div>
  );
}
