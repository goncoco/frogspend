import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../../../api";
import { accountLabel } from "../../../format";
import type { Bank } from "../../../types";
import { Icon } from "../../../ui/icons";
import { Button, EmptyState, Pill, Sheet, Switch, usePill } from "../../../ui/primitives";
import { bankMessage, consentText, enableSheet, lastRunText, shortDate, syncedText } from "./banks";

/** Ajustes › Bancos (guía: Ajustes › Bancos, paso 7a): encender o apagar el sync, ver cómo fue y reautorizar. */
export function BanksScreen(props: {
  onBack: () => void;
  onImport: () => void;
  onClassify: () => void;
  onSynced: () => void;
  onUnauthorized: () => void;
  /** Píldora con la que se entra (al volver de reautorizar). */
  initialPill?: string | null;
}) {
  const { onUnauthorized, onSynced } = props;
  const [banks, setBanks] = useState<Bank[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sheet, setSheet] = useState<{ bank: Bank; kind: "on" | "off" } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [arrived, setArrived] = useState<{ account: string; pending: number } | null>(null);
  const { pill, show, hide } = usePill();
  const today = new Date();

  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) return onUnauthorized();
      show(e instanceof Error ? e.message : "Error desconocido");
    },
    [onUnauthorized, show],
  );

  const load = useCallback(() => {
    api
      .banks()
      .then((bs) => {
        setBanks(bs);
        setError(null);
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) return onUnauthorized();
        setError(e instanceof Error ? e.message : "Error desconocido");
      });
  }, [onUnauthorized]);
  useEffect(load, [load]);
  useEffect(() => {
    if (props.initialPill) show(props.initialPill);
  }, [props.initialPill, show]);

  async function confirm() {
    if (!sheet) return;
    const { bank, kind } = sheet;
    const name = accountLabel(bank.account);
    setSheet(null);
    try {
      if (kind === "on") {
        await api.syncOn(bank.account);
        show(`Sync de ${name} encendido`);
      } else {
        const r = await api.syncOff(bank.account);
        show(r.csv_from ? `Sync de ${name} apagado · desde el ${shortDate(r.csv_from)}, por CSV` : `Sync de ${name} apagado`);
      }
    } catch (e) {
      fail(e);
    }
    load();
  }

  async function syncNow(bank: Bank) {
    setBusy(bank.account);
    setArrived(null);
    try {
      const r = await api.syncNow(bank.account);
      show(syncedText(bank.account, r));
      if (r.pending > 0) setArrived({ account: bank.account, pending: r.pending });
      if (r.imported > 0) onSynced();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
      load();
    }
  }

  async function reauth(bank: Bank) {
    try {
      const { url } = await api.reauth(bank.account);
      window.location.assign(url);
    } catch (e) {
      fail(e);
    }
  }

  const box = (b: Bank) => {
    const name = accountLabel(b.account);
    const run = lastRunText(b, today);
    const consent = consentText(b, today);
    const msg = bankMessage(b, today);
    const stopped = consent.bad && !consent.text.startsWith("caduca");
    return (
      <div className="bk" key={b.account}>
        <span className="bank">
          <Icon name="banco" size={16} />
          {name}
        </span>
        <div className="rbox">
          <div className="rsw">
            <Switch label="Sync diario" checked={b.sync_on} onChange={() => setSheet({ bank: b, kind: b.sync_on ? "off" : "on" })} />
          </div>
          <p className="rsw-detail">
            {b.sync_on ? `Lo trae el banco desde el ${shortDate(b.api_from!)}` : "Apagado: subes el CSV a mano"}
          </p>
        </div>
        <div className="facts">
          {b.sync_on ? (
            <>
              <div className="fr">
                <span>Último sync</span>
                <b className={run.bad ? "bad" : ""}>{run.text}</b>
              </div>
              <div className="fr">
                <span>Permiso del banco</span>
                <b className={consent.bad ? "bad" : ""}>{consent.text}</b>
              </div>
            </>
          ) : (
            <>
              <div className="fr">
                <span>Último movimiento por CSV</span>
                <b>{b.last_csv_day ? shortDate(b.last_csv_day) : "ninguno"}</b>
              </div>
              {consent.bad && (
                <div className="fr">
                  <span>Permiso del banco</span>
                  <b className="bad">{consent.text}</b>
                </div>
              )}
            </>
          )}
        </div>
        {msg && <p className={`bmsg${msg.bad ? " bad" : ""}`}>{msg.text}</p>}
        {!b.sync_on && consent.bad && (
          <Button variant="primary" onClick={() => void reauth(b)}>
            Reautorizar
          </Button>
        )}
        {b.sync_on && (
          <>
            <div className="sheet-actions">
              <Button disabled={b.synced_today || stopped || busy !== null} onClick={() => void syncNow(b)}>
                Sincronizar
              </Button>
              <Button variant={consent.bad ? "primary" : "secondary"} onClick={() => void reauth(b)}>
                Reautorizar
              </Button>
            </div>
            {b.synced_today && !stopped && (
              <p className="bwait">
                Hoy ya ha sincronizado. Vuelve mañana{b.account === "imagin" ? ": Imagin solo deja unas pocas consultas al día" : ""}.
              </p>
            )}
          </>
        )}
      </div>
    );
  };

  return (
    <div className="settings">
      <div className="bar">
        <Button variant="ghost" onClick={props.onBack}>
          ← Ajustes
        </Button>
      </div>
      <div className="settings-scroll">
        <div className="settings-page">
          <h1>Bancos</h1>
          <p className="snote">
            Cada mañana traigo lo de ayer de los bancos con el sync encendido. Entra como si lo importaras: tus reglas clasifican y lo demás
            espera en Clasificar.
          </p>
          {error && (
            <EmptyState title="No se han podido cargar los bancos" text={error}>
              <Button onClick={load}>Reintentar</Button>
            </EmptyState>
          )}
          {busy && <div className="busy">Sincronizando {accountLabel(busy)}…</div>}
          {arrived && (
            <div className="pend">
              <Icon name="t-clasificar" />
              <div className="pt">
                <b>{arrived.pending} por clasificar</b>
                <small>Acaban de llegar de {accountLabel(arrived.account)}</small>
              </div>
              <Button round onClick={props.onClassify}>
                Clasificar
              </Button>
            </div>
          )}
          {banks?.map(box)}
        </div>
      </div>
      {sheet && <BankSheet {...sheet} today={today} onClose={() => setSheet(null)} onConfirm={() => void confirm()} onImport={props.onImport} />}
      <Pill pill={pill} onAction={hide} />
    </div>
  );
}

function BankSheet(props: { bank: Bank; kind: "on" | "off"; today: Date; onClose: () => void; onConfirm: () => void; onImport: () => void }) {
  const { bank, kind } = props;
  const name = accountLabel(bank.account);
  const actions = (label: string) => (
    <div className="sheet-actions">
      <Button onClick={props.onClose}>Cancelar</Button>
      <Button variant="primary" onClick={props.onConfirm}>
        {label}
      </Button>
    </div>
  );
  let body;
  if (kind === "off") {
    const back = bank.off_from;
    body = back ? (
      <>
        <p className="bigq">Desde el {shortDate(back)} vuelves a subir CSV</p>
        <ul className="sheet-list">
          <li>
            Lo que trajo el banco hasta el día anterior se queda.
          </li>
          <li>
            Tu próximo CSV de {name}, que empiece el <b>{shortDate(back)}</b>. Lo de antes ya lo tienes y lo contaría en «Fuera de su canal».
          </li>
          <li>Puedes volver a encenderlo cuando quieras.</li>
        </ul>
        {actions("Apagar sync")}
      </>
    ) : (
      <>
        <p className="bigq">El banco aún no ha traído nada</p>
        <p className="sheet-note">Se queda como estaba antes de encenderlo: todo por CSV.</p>
        {actions("Apagar sync")}
      </>
    );
  } else {
    const s = enableSheet(bank, props.today);
    if (s.kind === "ok") {
      body = (
        <>
          <p className="bigq">Desde el {s.from} lo trae el banco</p>
          <ul className="sheet-list">
            {s.csvUntil && (
              <li>
                Hasta el <b>{s.csvUntil}</b> se queda lo que subiste por CSV, tal cual.
              </li>
            )}
            <li>Cada mañana entra lo del día anterior, con tus reglas aplicadas.</li>
            <li>
              Un CSV de {name} ya no mete nada desde el {s.from}: Importar lo cuenta en «Fuera de su canal».
            </li>
          </ul>
          {actions("Encender sync")}
        </>
      );
    } else if (s.kind === "hueco") {
      body = (
        <>
          <p className="bigq">Antes, sube un CSV de {name}</p>
          <p className="sheet-note">
            El banco solo me da los últimos 90 días, desde el {s.desde}. Tu último movimiento de {name} es del {s.ultimo}, así que del{" "}
            {s.faltaDesde} al {s.faltaHasta} quedaría un hueco que no traería nadie.
          </p>
          <p className="sheet-note">
            Exporta en {name} un CSV <b>del {s.faltaDesde} a ayer</b> e impórtalo. Luego vuelve aquí.
          </p>
          <div className="sheet-actions">
            <Button onClick={props.onClose}>Cancelar</Button>
            <Button variant="primary" onClick={props.onImport}>
              Ir a Importar
            </Button>
          </div>
        </>
      );
    } else {
      const text = {
        csv_hoy: `Tu último CSV de ${name} se importó el mismo día de su último movimiento, así que ese día puede estar a medias y lo que faltara no lo traería nadie. Sube un CSV exportado después de ese día y vuelve.`,
        sin_permiso: `No hay permiso del banco para ${name}, o ha caducado. Pulsa Reautorizar y vuelve.`,
        sin_movimientos: `Aún no hay ningún movimiento de ${name}. Sube primero un CSV para saber desde dónde empezar.`,
        ya_encendido: "Ya está encendido.",
      }[s.kind];
      body = (
        <>
          <p className="sheet-note">{text}</p>
          <Button onClick={props.onClose}>Cerrar</Button>
        </>
      );
    }
  }
  return (
    <Sheet title={`Sync de ${name}`} label={`Sync de ${name}`} onClose={props.onClose}>
      {body}
    </Sheet>
  );
}
