import { useCallback, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Icon } from "./icons";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost";
  round?: boolean;
};

export function Button({ variant = "secondary", round = false, className = "", ...rest }: ButtonProps) {
  const cls = ["btn", variant !== "secondary" && `btn-${variant}`, round && "btn-round", className].filter(Boolean).join(" ");
  return <button type="button" className={cls} {...rest} />;
}

export function Switch(props: { label: string; checked: boolean; disabled?: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      className="switch"
      aria-checked={props.checked}
      disabled={props.disabled}
      onClick={() => props.onChange(!props.checked)}
    >
      <span className="switch-track" aria-hidden="true" />
      {props.label}
    </button>
  );
}

export interface PillState {
  id: number;
  message: string;
  action?: { label: string; onClick: () => void };
}

const PILL_MS = 2500;

/** Píldora de aviso: dura 2,5 s y cada aviso nuevo reinicia el reloj. */
export function usePill() {
  const [pill, setPill] = useState<PillState | null>(null);
  const seq = useRef(0);
  const show = useCallback((message: string, action?: PillState["action"]) => {
    seq.current += 1;
    setPill({ id: seq.current, message, action });
  }, []);
  const hide = useCallback(() => setPill(null), []);
  useEffect(() => {
    if (!pill) return;
    const t = setTimeout(() => setPill((p) => (p?.id === pill.id ? null : p)), PILL_MS);
    return () => clearTimeout(t);
  }, [pill]);
  return { pill, show, hide };
}

export function Pill({ pill, onAction }: { pill: PillState | null; onAction: () => void }) {
  if (!pill) return null;
  return (
    <div className="pill" role="status" key={pill.id}>
      <span>{pill.message}</span>
      {pill.action && (
        <button
          type="button"
          onClick={() => {
            onAction();
            pill.action!.onClick();
          }}
        >
          {pill.action.label}
        </button>
      )}
    </div>
  );
}

export type Tab = "inicio" | "clasificar" | "historial" | "personas" | "ajustes";

const TABS: { id: Tab; label: string; icon: string }[] = [
  { id: "inicio", label: "Inicio", icon: "t-inicio" },
  { id: "clasificar", label: "Clasificar", icon: "t-clasificar" },
  { id: "historial", label: "Historial", icon: "t-historial" },
  { id: "personas", label: "Personas", icon: "t-personas" },
  { id: "ajustes", label: "Ajustes", icon: "t-ajustes" },
];

export function TabBar({ tab, pending, onTab }: { tab: Tab; pending: number; onTab: (t: Tab) => void }) {
  return (
    <nav className="tabs" aria-label="Pestañas">
      {TABS.map((t) => (
        <button
          key={t.id}
          type="button"
          className="tab"
          aria-current={tab === t.id ? "page" : undefined}
          onClick={() => onTab(t.id)}
        >
          <span className="tab-icon">
            <Icon name={t.icon} size={24} />
            {t.id === "clasificar" && pending > 0 && (
              <b className="bubble" aria-label={`${pending} por clasificar`}>
                {pending}
              </b>
            )}
          </span>
          {t.label}
        </button>
      ))}
    </nav>
  );
}

export function EmptyState({ title, text, children }: { title: string; text: string; children?: ReactNode }) {
  return (
    <div className="empty">
      <h1>{title}</h1>
      <p>{text}</p>
      {children}
    </div>
  );
}

/** Hoja inferior (guía: Hoja inferior): Dividir, el selector de persona y las acciones de la ficha. */
export function Sheet(props: { title: ReactNode; label: string; onClose: () => void; closeLabel?: string; children: ReactNode }) {
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") props.onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [props.onClose]);
  return (
    <>
      <div className="scrim" onClick={props.onClose} />
      <div className="sheet" role="dialog" aria-modal="true" aria-label={props.label}>
        <div className="sheet-head">
          <b>{props.title}</b>
          <Button variant="ghost" onClick={props.onClose}>
            {props.closeLabel ?? "Cerrar"}
          </Button>
        </div>
        {props.children}
      </div>
    </>
  );
}

/** Campo de importe: cifras tabulares a la derecha, € fijo y teclado decimal. */
export function AmountInput(props: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  big?: boolean;
  placeholder?: string;
}) {
  return (
    <span className={`amount-input${props.big ? " big" : ""}`}>
      <input
        id={props.id}
        inputMode="decimal"
        autoComplete="off"
        aria-label={props.label}
        placeholder={props.placeholder}
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
      />
      <i aria-hidden="true">€</i>
    </span>
  );
}

/** Control segmentado: dos o más modos con nombre. La opción activa, en acento suave con borde. */
export function Segmented<T extends string>(props: { options: [T, string][]; value: T; onChange: (v: T) => void; wide?: boolean }) {
  return (
    <div className={`segmented${props.wide ? " wide" : ""}`} role="group">
      {props.options.map(([v, label]) => (
        <button key={v} type="button" aria-pressed={v === props.value} onClick={() => props.onChange(v)}>
          {label}
        </button>
      ))}
    </div>
  );
}

/** Inicial de una persona en un círculo neutro. */
export function Initial({ name, large = false, plus = false }: { name: string; large?: boolean; plus?: boolean }) {
  const cls = ["initial", large && "large", plus && "plus"].filter(Boolean).join(" ");
  return (
    <span className={cls} aria-hidden="true">
      {plus ? "+" : name.trim().charAt(0).toUpperCase() || "?"}
    </span>
  );
}
