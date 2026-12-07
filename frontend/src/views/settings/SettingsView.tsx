import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../api";
import { accountLabel } from "../../format";
import type { Account, Bank, Category, ImportResult, Rule } from "../../types";
import { Icon } from "../../ui/icons";
import { Button } from "../../ui/primitives";
import { accountLine, bankOf, lastDay } from "./importing";
import { BanksScreen } from "./banks/BanksScreen";
import { banksSummary, reauthText, type BankReturn } from "./banks/banks";
import { CategoriesScreen } from "./categories/CategoriesScreen";
import { RulesScreen } from "./rules/RulesScreen";
import "./settings.css";

type Outcome = { name: string; result: ImportResult } | { name: string; error: string };

/** Ajustes (§9). Reglas (6b-1), Categorías (6b-2), Importar y Bancos (7a) funcionan; Avisos llega en el 7b. */
export default function SettingsView(props: {
  active: boolean;
  onImported: () => void;
  /** Cambió una categoría: Clasificar recarga su cuadrícula. */
  onCategoriesChanged: () => void;
  onClassify: () => void;
  onUnauthorized: () => void;
  /** Vuelta de reautorizar en el banco: se abre Bancos y se guarda el permiso nuevo. */
  bankReturn?: BankReturn | null;
}) {
  const { onUnauthorized, bankReturn } = props;
  const [screen, setScreen] = useState<"menu" | "import" | "rules" | "categories" | "banks">(bankReturn ? "banks" : "menu");
  const [banks, setBanks] = useState<Bank[] | null>(null);
  const [bankPill, setBankPill] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [rules, setRules] = useState<Rule[] | null>(null);
  const [categories, setCategories] = useState<Category[] | null>(null);

  const loadAccounts = useCallback(() => {
    api
      .accounts()
      .then(setAccounts)
      .catch((e) => e instanceof ApiError && e.status === 401 && onUnauthorized());
  }, [onUnauthorized]);
  const loadRules = useCallback(() => {
    api
      .rules()
      .then(setRules)
      .catch((e) => e instanceof ApiError && e.status === 401 && onUnauthorized());
  }, [onUnauthorized]);
  const loadCategories = useCallback(() => {
    api
      .categories()
      .then(setCategories)
      .catch((e) => e instanceof ApiError && e.status === 401 && onUnauthorized());
  }, [onUnauthorized]);
  const loadBanks = useCallback(() => {
    api
      .banks()
      .then(setBanks)
      .catch((e) => e instanceof ApiError && e.status === 401 && onUnauthorized());
  }, [onUnauthorized]);
  useEffect(() => {
    if (props.active && screen === "menu") {
      loadAccounts();
      loadRules();
      loadCategories();
      loadBanks();
    }
  }, [props.active, screen, loadAccounts, loadRules, loadCategories, loadBanks]);
  // Se guarda una sola vez el permiso que trae la vuelta del banco
  useEffect(() => {
    if (!bankReturn) return;
    if ("error" in bankReturn) return setBankPill("No se ha cambiado nada");
    api
      .bankCallback(bankReturn.code, bankReturn.state)
      .then((r) => setBankPill(reauthText(r.account, r.consent_until)))
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) return onUnauthorized();
        setBankPill(e instanceof Error ? e.message : "Error desconocido");
      });
  }, [bankReturn, onUnauthorized]);

  if (screen === "categories")
    return <CategoriesScreen onBack={() => setScreen("menu")} onChanged={props.onCategoriesChanged} onUnauthorized={onUnauthorized} />;

  if (screen === "banks")
    return (
      <BanksScreen
        key={bankPill ?? ""}
        initialPill={bankPill}
        onBack={() => setScreen("menu")}
        onImport={() => setScreen("import")}
        onClassify={props.onClassify}
        onSynced={props.onImported}
        onUnauthorized={onUnauthorized}
      />
    );

  if (screen === "rules") return <RulesScreen onBack={() => setScreen("menu")} onUnauthorized={onUnauthorized} />;

  if (screen === "import")
    return (
      <ImportScreen
        accounts={accounts}
        onBack={() => setScreen("menu")}
        onImported={() => {
          loadAccounts();
          props.onImported();
        }}
        onClassify={props.onClassify}
        onUnauthorized={onUnauthorized}
      />
    );

  const today = new Date();
  const banksLine = banks ? banksSummary(banks, today) : null;
  const row = (icon: string, title: string, sub: string, onClick?: () => void, bad = false) => (
    <button type="button" className="srow" aria-disabled={!onClick} onClick={onClick}>
      <Icon name={icon} />
      <span className="sm">
        <b>{title}</b>
        <small className={bad ? "bad" : undefined}>{sub}</small>
      </span>
      {onClick && <span className="chev">›</span>}
    </button>
  );
  return (
    <div className="settings">
      <div className="settings-scroll">
        <div className="settings-page">
          <h1>Ajustes</h1>
          <div className="slist">
            {row("suscripciones", "Reglas", rules ? `${rules.filter((r) => r.active).length} activas` : "", () => setScreen("rules"))}
            {row(
              "otros",
              "Categorías",
              categories
                ? `${categories.filter((c) => c.kind === "expense").length} de gasto · ${categories.filter((c) => c.kind === "income").length} de ingreso`
                : "",
              () => setScreen("categories"),
            )}
            {row("otros-ingresos", "Importar", accounts.length ? accountLine(accounts, today) : "Sube un CSV de tu banco", () => setScreen("import"))}
            {row("banco", "Bancos", banksLine?.text ?? "", () => setScreen("banks"), banksLine?.bad)}
            {row("t-clasificar", "Avisos", "Llega en el paso 7b")}
          </div>
        </div>
      </div>
    </div>
  );
}

function ImportScreen(props: {
  accounts: Account[];
  onBack: () => void;
  onImported: () => void;
  onClassify: () => void;
  onUnauthorized: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const today = new Date();

  async function upload(file: File) {
    setBusy(file.name);
    setOutcome(null);
    try {
      const result = await api.importFile(file);
      setOutcome({ name: file.name, result });
      if (result.imported > 0) props.onImported();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return props.onUnauthorized();
      setOutcome({ name: file.name, error: e instanceof Error ? e.message : "Error desconocido" });
    } finally {
      setBusy(null);
      if (input.current) input.current.value = ""; // poder subir el mismo fichero otra vez
    }
  }

  return (
    <div className="settings">
      <div className="bar">
        <Button variant="ghost" onClick={props.onBack}>
          ← Ajustes
        </Button>
      </div>
      <div className="settings-scroll">
        <div className="settings-page">
          <h1>Importar</h1>
          <p className="snote">Sube el CSV que exportas de imagin o de Revolut. El banco lo reconozco solo, y lo que ya estaba no se duplica.</p>
          {props.accounts.length > 0 && (
            <div className="kv">
              {props.accounts.map((a) => (
                <div className="kr" key={a.name}>
                  <span className="kl">
                    <Icon name="banco" size={16} />
                    {accountLabel(a.name)}
                  </span>
                  <span>{a.last_booked_at ? <>último movimiento <b>{lastDay(a.last_booked_at, today)}</b></> : "sin movimientos"}</span>
                </div>
              ))}
            </div>
          )}
          <input
            ref={input}
            type="file"
            hidden
            accept=".csv,text/csv,text/comma-separated-values,.xls,.xlsx"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void upload(file);
            }}
          />
          <Button variant="primary" className="btn-block" disabled={busy !== null} onClick={() => input.current?.click()}>
            Elegir fichero
          </Button>
          {busy && (
            <div className="busy" role="status">
              Importando {busy}…
            </div>
          )}
          {outcome && "error" in outcome && (
            <div className="kv err" role="alert">
              <div className="kt">
                No se ha importado nada
                <small>{outcome.name}</small>
              </div>
              <p className="kmsg">{outcome.error}</p>
            </div>
          )}
          {outcome && "result" in outcome && <ImportSummary name={outcome.name} r={outcome.result} onClassify={props.onClassify} />}
        </div>
      </div>
    </div>
  );
}

function ImportSummary({ name, r, onClassify }: { name: string; r: ImportResult; onClassify: () => void }) {
  return (
    <>
      <div className="kv" role="status">
        <div className="kt">
          {name}
          <small>
            {bankOf(r.source)} · {r.rows_in_file} filas en el fichero
          </small>
        </div>
        <div className="kr">
          <span>Nuevos</span>
          <b>{r.imported}</b>
        </div>
        <div className="kr">
          <span>Ya estaban</span>
          <b>{r.skipped_duplicates}</b>
        </div>
        {r.skipped_other_channel > 0 && (
          <div className="kr">
            <span>Fuera de su canal</span>
            <b>{r.skipped_other_channel}</b>
          </div>
        )}
        {r.imported > 0 && (
          <div className="kr">
            <span>Clasificados por tus reglas</span>
            <b>{r.by_rule}</b>
          </div>
        )}
      </div>
      {r.imported > 0 ? (
        r.pending > 0 && (
          <div className="pend">
            <Icon name="t-clasificar" />
            <div className="pt">
              <b>{r.pending} por clasificar</b>
              <small>Han entrado como pendientes</small>
            </div>
            <Button round onClick={onClassify}>
              Clasificar
            </Button>
          </div>
        )
      ) : (
        <p className="snote">Ya lo tenías entero: no se ha duplicado nada.</p>
      )}
    </>
  );
}
