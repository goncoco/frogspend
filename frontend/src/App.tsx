import { useCallback, useState } from "react";
import { api, ApiError, clearToken, getToken, setToken } from "./api";
import type { HistoryFilter } from "./types";
import { Button, TabBar, type Tab } from "./ui/primitives";
import ClassifyView from "./views/classify/ClassifyView";
import HistoryView from "./views/history/HistoryView";
import HomeView from "./views/home/HomeView";
import PersonsView from "./views/persons/PersonsView";
import SettingsView from "./views/settings/SettingsView";
import { readBankReturn, type BankReturn } from "./views/settings/banks/banks";

/** Si se vuelve de reautorizar en el banco, se lee una vez y se limpia la URL (paso 7a). */
function takeBankReturn(): BankReturn | null {
  const r = readBankReturn(window.location.search);
  if (r) window.history.replaceState(null, "", window.location.pathname);
  return r;
}

export default function App() {
  const [authed, setAuthed] = useState(Boolean(getToken()));
  const [bankReturn] = useState(takeBankReturn);
  const [tab, setTab] = useState<Tab>(bankReturn ? "ajustes" : "clasificar");
  const [pending, setPending] = useState(0);
  const [history, setHistory] = useState<HistoryFilter | null>(null);
  const [immersive, setImmersive] = useState(false);
  const [reloadKey, setReloadKey] = useState(0); // Clasificar recarga sus pendientes tras importar

  const openTab = useCallback((t: Tab) => {
    if (t !== "historial") setHistory(null);
    setTab(t);
  }, []);

  const onUnauthorized = useCallback(() => {
    clearToken();
    setAuthed(false);
  }, []);

  if (!authed) return <Cover onOk={() => setAuthed(true)} />;

  return (
    <div className="app">
      <main className="app-main">
        {/* Clasificar se queda montada para no perder la sesión al cambiar de pestaña */}
        <div className="app-main" hidden={tab !== "clasificar"}>
          <ClassifyView
            active={tab === "clasificar"}
            reloadKey={reloadKey}
            onPendingChange={setPending}
            onUnauthorized={onUnauthorized}
          />
        </div>
        {tab === "inicio" && (
          <HomeView
            active
            onUnauthorized={onUnauthorized}
            onClassify={() => openTab("clasificar")}
            onPersons={() => openTab("personas")}
            onHistory={(f) => {
              setHistory(f);
              setTab("historial");
            }}
          />
        )}
        {tab === "personas" && <PersonsView active onUnauthorized={onUnauthorized} />}
        {tab === "historial" && (
          <HistoryView
            active
            filter={history}
            onBack={history ? () => openTab("inicio") : null}
            onUnauthorized={onUnauthorized}
            onImmersive={setImmersive}
          />
        )}
        {tab === "ajustes" && (
          <SettingsView
            active
            onImported={() => setReloadKey((k) => k + 1)}
            onCategoriesChanged={() => setReloadKey((k) => k + 1)}
            onClassify={() => openTab("clasificar")}
            onUnauthorized={onUnauthorized}
            bankReturn={bankReturn}
          />
        )}
      </main>
      {!immersive && <TabBar tab={tab} pending={pending} onTab={openTab} />}
    </div>
  );
}

function Cover({ onOk }: { onOk: () => void }) {
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setToken(value.trim());
    try {
      await api.categories();
      onOk();
    } catch (err) {
      clearToken();
      setError(
        err instanceof ApiError && err.status === 401
          ? "Ese token no vale. Está en API_TOKEN del .env del servidor."
          : err instanceof Error
            ? err.message
            : "Sin conexión con el servidor",
      );
    }
  }

  return (
    <div className="app">
      <form className="cover" onSubmit={submit}>
        <h1>Frogspend</h1>
        <label htmlFor="token" className="sr-only">
          Token de acceso
        </label>
        <input
          id="token"
          className="field"
          type="password"
          autoComplete="current-password"
          placeholder="Token de acceso"
          value={value}
          onChange={(e) => setValue(e.target.value)}
        />
        <Button variant="primary" type="submit" disabled={!value.trim()}>
          Entrar
        </Button>
        {error && <p className="error">{error}</p>}
      </form>
    </div>
  );
}
