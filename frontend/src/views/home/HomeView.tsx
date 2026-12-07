import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../api";
import { amount, money } from "../../money";
import { compareLabel, diffShort, diffText, pendingWhere, periodLabel, periodName, previousName, shiftDay } from "../../period";
import type { HistoryFilter, HomeData, HomeFigures, Period, Person } from "../../types";
import { Icon } from "../../ui/icons";
import { Button, EmptyState, Segmented } from "../../ui/primitives";
import { PersonTotals } from "../persons/PersonTotals";
import { CategoryBars } from "./CategoryBars";
import { MonthChart, Saving } from "./MonthChart";
import "./home.css";

const cents = (s: string) => Math.round(Number(s) * 100);
const PERIODS: [Period, string][] = [
  ["week", "Sem"],
  ["month", "Mes"],
  ["year", "Año"],
  ["total", "Total"],
];

interface Request {
  period: Period;
  day?: string; // undefined = hoy
}

/** Las cifras en pantalla son de otro periodo que el pedido: todavía cargando, o falló la petición. */
export function isStale(want: Request, got: Request | null): boolean {
  return got === null || got.period !== want.period || got.day !== want.day;
}

/** Inicio (§8): ahorro, ingresos y gasto del periodo, su comparación, barras y gasto por mes. */
export default function HomeView(props: {
  active: boolean;
  onUnauthorized: () => void;
  onClassify: () => void;
  onPersons: () => void;
  onHistory: (f: HistoryFilter) => void;
}) {
  const { active, onUnauthorized } = props;
  const [period, setPeriod] = useState<Period>("month");
  const [day, setDay] = useState<string | undefined>(undefined); // undefined = hoy
  const [data, setData] = useState<HomeData | null>(null);
  const [loaded, setLoaded] = useState<Request | null>(null); // lo que se pidió para `data`
  const [persons, setPersons] = useState<Person[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [month, setMonth] = useState<string | null>(null); // mes seleccionado en la gráfica
  const [monthData, setMonthData] = useState<HomeData | null>(null);
  const scroller = useRef<HTMLDivElement>(null);

  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      setError(e instanceof Error ? e.message : "Error desconocido");
    },
    [onUnauthorized],
  );

  useEffect(() => {
    if (!active) return;
    let live = true;
    Promise.all([api.home(period, day), api.persons()])
      .then(([d, ps]) => {
        if (!live) return;
        setData(d);
        setLoaded({ period, day });
        setPersons(ps);
        setError(null);
      })
      .catch((e) => live && fail(e));
    return () => {
      live = false;
    };
  }, [active, period, day, fail]);

  useEffect(() => {
    if (!month) return setMonthData(null);
    let live = true;
    api
      .home("month", `${month}-01`)
      .then((d) => live && setMonthData(d))
      .catch((e) => live && fail(e));
    return () => {
      live = false;
    };
  }, [month, fail]);

  /** Cambiar de periodo quita el mes elegido y vuelve arriba; nada más mueve el scroll. */
  const go = (p: Period, d: string | undefined) => {
    setPeriod(p);
    setDay(d);
    setMonth(null);
    scroller.current?.scrollTo({ top: 0 });
  };

  if (!data) {
    return error ? <EmptyState title="Inicio" text={error} /> : <div className="home" />;
  }

  // Todas las etiquetas salen del periodo de las cifras, nunca del pedido: así nunca hay
  // cifras de noviembre bajo «2026». Mientras no coinciden, todo atenuado y sin flechas.
  const stale = isStale({ period, day }, loaded);
  const view = data.period;
  const { summary: s, compare: c } = data;
  const incomplete = s.pending.count > 0;
  const prevIncomplete = c !== null && c.pending_count > 0;
  const tag = incomplete ? <span className="inc">incompleto</span> : null;
  const long = (k: keyof HomeFigures, pct: boolean) =>
    !c
      ? null
      : prevIncomplete
        ? `${previousName(view, c.from)} tiene ${c.pending_count} sin clasificar`
        : diffText(cents(s[k]), cents(c[k]), pct);
  const short = (k: keyof HomeFigures) => (!c ? null : prevIncomplete ? "—" : diffShort(cents(s[k]), cents(c[k])));

  const barsFrom = month && monthData ? monthData : data;
  const barsTitle = month ? `Por categoría · ${periodName("month", `${month}-01`, "")}` : "Por categoría";
  const pick = (category: string) => // el id de la categoría
    props.onHistory({
      category,
      period: barsFrom.period,
      from: barsFrom.from,
      to: barsFrom.to,
      label: periodName(barsFrom.period, barsFrom.from, barsFrom.to),
    });

  return (
    <div className="home">
      <div className="home-scroll" ref={scroller}>
        <div className="home-page">
          <div className="psel">
            <Segmented options={PERIODS} value={period} onChange={(p) => go(p, p === period ? undefined : day)} />
            {view === "total" ? (
              <span className="plabel">{periodLabel("total", data.from, data.to)}</span>
            ) : (
              <>
                <button
                  type="button"
                  className="arrow"
                  aria-label="Anterior"
                  disabled={stale || data.from <= data.first_day}
                  onClick={() => go(period, shiftDay(data.from, data.to, -1))}
                >
                  <Icon name="izq" size={18} />
                </button>
                <button type="button" className="plabel" onClick={() => go(period, undefined)}>
                  {periodLabel(view, data.from, data.to)}
                </button>
                <button
                  type="button"
                  className="arrow"
                  aria-label="Siguiente"
                  disabled={stale || data.is_current}
                  onClick={() => go(period, shiftDay(data.from, data.to, 1))}
                >
                  <Icon name="der" size={18} />
                </button>
              </>
            )}
          </div>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <div className={`home-body${stale ? " stale" : ""}`} aria-busy={stale}>
            {c && <p className="cmpref">{compareLabel(view, c.from, c.to)}</p>}

            {incomplete && (
              <div className="pend" role="status">
                <Icon name="t-clasificar" />
                <div className="pt">
                  <b>
                    {s.pending.count} sin clasificar {pendingWhere(view, data.from, data.is_current)}
                  </b>
                  <small>{pendingMoney(s.pending.out, s.pending.in)}</small>
                </div>
                <Button round onClick={props.onClassify}>
                  Clasificar
                </Button>
              </div>
            )}

            <div className="hero">
              <span className="flabel">Ahorro{tag}</span>
              <span className="big">
                <Saving value={s.saving} />
              </span>
              {c && <span className="cmp">{long("saving", false)}</span>}
            </div>
            <div className="ftiles">
              <div className="ftile">
                <span className="flabel">Ingresos{tag}</span>
                <span className="v">{amount(cents(s.income))}</span>
                {c && <span className="d">{short("income")}</span>}
              </div>
              <button type="button" className="ftile tap" aria-expanded={open} aria-controls="gasto-detalle" onClick={() => setOpen(!open)}>
                <span className="flabel">
                  Gasto total{tag}
                  <span className="caret">
                    <Icon name="abajo" size={16} />
                  </span>
                </span>
                <span className="v">{amount(cents(s.spending))}</span>
                {c && <span className="d">{short("spending")}</span>}
              </button>
            </div>
            {open && (
              <div className="gdetail" id="gasto-detalle">
                <div className="grow">
                  <span className="gl">Gasto normal</span>
                  <span className="gv">{amount(cents(s.normal))}</span>
                  {c && <span className="gd">{long("normal", true)}</span>}
                </div>
                <div className="grow">
                  <span className="gl">Excepcional</span>
                  <span className="gv">{amount(cents(s.exceptional))}</span>
                  {c && <span className="gd">{long("exceptional", false)}</span>}
                </div>
              </div>
            )}

            {data.months && (
              <MonthChart
                months={data.months}
                year={view === "year" ? Number(data.from.slice(0, 4)) : null}
                selected={month}
                onSelect={setMonth}
                onOpen={(m) => go("month", `${m}-01`)}
              />
            )}

            {/* Mientras llega el mes nuevo se quedan las barras anteriores, atenuadas: sin parpadeos */}
            <CategoryBars
              rows={barsFrom.summary.categories}
              title={barsTitle}
              loading={month !== null && monthData?.from !== `${month}-01`}
              onPick={pick}
            />

            <PersonTotals list={persons} onClick={props.onPersons} />
          </div>
        </div>
      </div>
    </div>
  );
}

/** "312,40 € que salen y 20,00 € que entran sin clasificar": un pendiente aún no es gasto ni ingreso. */
function pendingMoney(out: string, inn: string): string {
  const parts = [];
  if (cents(out)) parts.push(`${money(cents(out))} que salen`);
  if (cents(inn)) parts.push(`${money(cents(inn))} que entran`);
  return parts.length ? `${parts.join(" y ")} sin clasificar` : "";
}
