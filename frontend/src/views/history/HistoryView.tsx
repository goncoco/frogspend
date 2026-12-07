import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { api, ApiError } from "../../api";
import { eur, merchant } from "../../format";
import { periodLabel, shiftDay } from "../../period";
import type { HistoryFilter, HistoryItem, HistoryPage, HistoryPeriod, HistoryQuery, TxDetail } from "../../types";
import { categoryVars } from "../../ui/categoryColors";
import { Icon } from "../../ui/icons";
import { Button, EmptyState, Pill, Segmented, usePill } from "../../ui/primitives";
import { describeState, originText, queryFromHome, reloadSize, rowDate, stateIcon } from "./describe";
import { FilterButtons, FilterSheet, SearchField, type FilterKind, type Lookups } from "./Filters";
import { Reclassify } from "./Reclassify";
import { TxDetailView } from "./TxDetail";
import "./history.css";

const PERIODS: [HistoryPeriod, string][] = [
  ["all", "Todo"],
  ["week", "Sem"],
  ["month", "Mes"],
  ["year", "Año"],
];

export default function HistoryView(props: {
  active: boolean;
  filter: HistoryFilter | null;
  onBack: (() => void) | null;
  onUnauthorized: () => void;
  /** Reclasificar ocupa la pantalla entera: la app esconde la barra de pestañas. */
  onImmersive: (on: boolean) => void;
}) {
  const { onUnauthorized, onImmersive } = props;
  const [lookups, setLookups] = useState<Lookups | null>(null);
  const [query, setQuery] = useState<HistoryQuery | null>(null);
  const [text, setText] = useState("");
  const [page, setPage] = useState<HistoryPage | null>(null);
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [sheet, setSheet] = useState<FilterKind | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [detail, setDetail] = useState<TxDetail | null>(null);
  const [reclass, setReclass] = useState(false);
  const [changed, setChanged] = useState(false); // al volver a la lista, recargarla
  const { pill, show, hide } = usePill();
  const asked = useRef(0); // la última petición: una respuesta vieja no pisa a una nueva
  const wanted = useRef<string | null>(null); // la ficha que se ha pedido la última
  const listed = useRef(false); // ya hay una lista pintada: los errores van a la píldora

  const message = (e: unknown) => (e instanceof Error ? e.message : "Error desconocido");
  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      // Con la lista pintada, un fallo se dice sin borrarla: la de antes no es la del filtro nuevo
      if (listed.current) show(`No se ha podido cargar: ${message(e)}`);
      else setError(message(e));
    },
    [onUnauthorized, show],
  );

  const loadLookups = useCallback(() => {
    setError(null);
    Promise.all([api.categories(), api.persons(), api.accounts(), api.rules()])
      .then(([categories, persons, accounts, rules]) => {
        setLookups({ categories, persons, accounts, rules });
        setQuery(props.filter ? queryFromHome(props.filter) : { period: "all" });
      })
      .catch(fail);
  }, [props.filter, fail]);

  useEffect(() => {
    loadLookups();
  }, [loadLookups]);

  const load = useCallback(
    (q: HistoryQuery, offset: number, limit = 50) => {
      const n = ++asked.current;
      setError(null);
      api
        .history(q, offset, limit)
        .then((res) => {
          if (n !== asked.current) return;
          listed.current = true;
          setPage(res);
          setItems((prev) => (offset === 0 ? res.items : [...prev, ...res.items]));
        })
        .catch(fail);
    },
    [fail],
  );

  useEffect(() => {
    if (query) load(query, 0);
  }, [query, load]);

  // La búsqueda se lanza 250 ms después de dejar de escribir
  useEffect(() => {
    const t = setTimeout(() => setQuery((q) => (q && (q.q ?? "") !== text.trim() ? { ...q, q: text.trim() || undefined } : q)), 250);
    return () => clearTimeout(t);
  }, [text]);

  const loadDetail = useCallback(
    (id: string) => {
      wanted.current = id;
      setDetail(null);
      api
        .txDetail(id)
        .then((d) => {
          if (wanted.current === id) setDetail(d);
        })
        .catch((e) => {
          if (e instanceof ApiError && e.status === 401) return onUnauthorized();
          if (wanted.current !== id) return;
          setOpen(null);
          show(message(e));
        });
    },
    [onUnauthorized, show],
  );

  useEffect(() => {
    if (open) loadDetail(open);
  }, [open, loadDetail]);

  // Al volver a la pestaña: reglas nuevas (filtro Origen) y lo que cambió fuera (Reaplicar, Clasificar)
  const wasActive = useRef(props.active);
  useEffect(() => {
    if (props.active && !wasActive.current) {
      api.rules().then((rules) => setLookups((l) => (l ? { ...l, rules } : l))).catch(fail);
      if (query) load(query, 0, reloadSize(items.length));
    }
    wasActive.current = props.active;
  }, [props.active]); // solo al cambiar de pestaña: el cierre ya ve query e items de este render

  useEffect(() => {
    onImmersive(reclass);
    return () => onImmersive(false);
  }, [reclass, onImmersive]);

  // Recarga lo que ya estaba cargado, para no perder las filas ni el sitio
  const reloadList = () => query && load(query, 0, reloadSize(items.length));

  const closeDetail = () => {
    wanted.current = null;
    setOpen(null);
    setDetail(null);
    if (changed) reloadList();
    setChanged(false);
  };

  const saved = (id: string, label: string) => {
    setReclass(false);
    setChanged(true);
    loadDetail(id);
    show(label, {
      label: "Deshacer",
      onClick: () => {
        hide();
        api
          .undo(id)
          .then(() => {
            // Si ya has vuelto a la lista, es ella la que tiene que enseñar lo deshecho
            if (wanted.current === id) loadDetail(id);
            else reloadList();
            show("Deshecho");
          })
          .catch((e) => (e instanceof ApiError && e.status === 401 ? onUnauthorized() : show(message(e))));
      },
    });
  };

  const set = (patch: Partial<HistoryQuery>) => setQuery((q) => (q ? { ...q, ...patch } : q));
  const pickPeriod = (p: HistoryPeriod) => set({ period: p, day: p === query?.period || p === "all" ? undefined : query?.day });
  const clear = () => {
    setText("");
    setQuery({ period: "all" });
  };

  if (error && !page)
    return (
      <EmptyState title="No se ha podido cargar el Historial" text={error}>
        <Button onClick={() => (query ? load(query, 0) : loadLookups())}>Reintentar</Button>
      </EmptyState>
    );
  if (!lookups || !query || !page) return <EmptyState title="Cargando" text="Trayendo tus movimientos" />;

  const filtered = Boolean(query.period !== "all" || query.category || query.account || query.person || query.origin || query.q);
  const today = new Date();

  const pillEl = <Pill pill={pill} onAction={hide} />;
  if (open && reclass && detail && lookups)
    return (
      <>
        <Reclassify
          detail={detail}
          persons={lookups.persons}
          categories={lookups.categories}
          onBack={() => setReclass(false)}
          onSaved={(label) => saved(detail.tx.id, label)}
          say={(m) => show(m)}
          fail={(e) => (e instanceof ApiError && e.status === 401 ? onUnauthorized() : show(message(e)))}
        />
        {pillEl}
      </>
    );

  const startReclass = () => {
    setReclass(true);
    // Los botones de persona enseñan el saldo de hoy
    api.persons().then((persons) => setLookups((l) => (l ? { ...l, persons } : l))).catch(() => undefined);
  };
  const detailEl =
    open &&
    (detail ? (
      <TxDetailView detail={detail} onBack={closeDetail} onReclassify={startReclass} />
    ) : (
      <EmptyState title="Cargando" text="Trayendo el movimiento" />
    ));

  // La lista se queda montada debajo de la ficha: al volver conserva filtros y scroll
  return (
    <>
      {detailEl}
      <div className="history" hidden={Boolean(open)}>
        {props.onBack && (
          <div className="bar">
            <Button variant="ghost" onClick={props.onBack}>
              ← Inicio
            </Button>
          </div>
        )}
        <div className="history-scroll">
          <div className="history-page">
            {!props.onBack && <h1>Historial</h1>}
            <SearchField value={text} onChange={setText} />
            <div className="psel">
              <Segmented options={PERIODS} value={query.period} onChange={pickPeriod} />
              {page.from && page.to && query.period !== "all" && (
                <>
                  <button type="button" className="arrow" aria-label="Anterior" disabled={page.from <= page.first_day} onClick={() => set({ day: shiftDay(page.from!, page.to!, -1) })}>
                    <Icon name="izq" size={18} />
                  </button>
                  <button type="button" className="plabel" onClick={() => set({ day: undefined })}>
                    {periodLabel(query.period, page.from, page.to)}
                  </button>
                  <button type="button" className="arrow" aria-label="Siguiente" disabled={page.is_current} onClick={() => set({ day: shiftDay(page.from!, page.to!, 1) })}>
                    <Icon name="der" size={18} />
                  </button>
                </>
              )}
            </div>
            <FilterButtons query={query} lookups={lookups} onOpen={setSheet} />
            <div className="hcount">
              <span>
                {page.total} {page.total === 1 ? "movimiento" : "movimientos"}
              </span>
              {filtered && (
                <button type="button" className="hclear" onClick={clear}>
                  Quitar filtros
                </button>
              )}
            </div>
            {items.length === 0 ? (
              <div className="hempty">
                <b>Nada con estos filtros</b>
                <p>Prueba a quitar alguno o a cambiar el periodo.</p>
              </div>
            ) : (
              <div className="hlist">
                {items.map((it) => (
                  <Row key={it.id} item={it} today={today} onOpen={() => setOpen(it.id)} />
                ))}
              </div>
            )}
            {page.total > items.length && (
              <button type="button" className="hmore" onClick={() => load(query, items.length)}>
                Ver {Math.min(50, page.total - items.length)} más
              </button>
            )}
          </div>
        </div>
        {sheet && (
          <FilterSheet
            kind={sheet}
            query={query}
            lookups={lookups}
            onClose={() => setSheet(null)}
            onPick={(v) => {
              set({ [sheet]: v || undefined });
              setSheet(null);
            }}
          />
        )}
      </div>
      {pillEl}
    </>
  );
}

/** Fila H1: fecha a la izquierda, comercio y clasificación con quién la puso, importe a la derecha. */
function Row({ item, today, onOpen }: { item: HistoryItem; today: Date; onOpen: () => void }) {
  const income = Number(item.amount_eur) > 0;
  const { icon, color } = stateIcon(item);
  const split = item.state.persons.length > 0 && item.state.category !== null;
  return (
    <button type="button" className="hrow" onClick={onOpen}>
      <span className="hd">{rowDate(item.booked_at, today)}</span>
      <span className="hm">
        <b>{merchant(item)}</b>
        <small>
          <span className="cat" style={categoryVars(color) as CSSProperties}>
            <Icon name={icon} size={15} />
          </span>
          <span className="ht">
            {describeState(item.state, income)} · {originText(item.origin)}
          </span>
        </small>
      </span>
      <span className="hv">
        <b className={income ? "pos" : "neg"}>{eur(item.amount_eur)}</b>
        {split && <small>tu parte {eur(item.mine).slice(1)}</small>}
      </span>
    </button>
  );
}
