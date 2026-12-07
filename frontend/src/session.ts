import type { Tx } from "./types";

/**
 * Sesión de Clasificar (§6.3): orden, saltar y deshacer viven en el cliente.
 * Recargar vuelve al orden cronológico que da la API.
 */
export interface State {
  queue: Tx[];
  done: { tx: Tx; label: string }[];
  total: number;
  /** Posición de cada movimiento en el orden cronológico de la API: la lista se pinta siempre así. */
  rank: Record<string, number>;
}

export type Action =
  | { kind: "load"; txs: Tx[] }
  | { kind: "applied"; id: string; label: string }
  | { kind: "skip" }
  | { kind: "failed"; id: string }
  | { kind: "undone" }
  | { kind: "jump"; id: string }
  | { kind: "removed"; ids: string[] };

export const initial: State = { queue: [], done: [], total: 0, rank: {} };

export function reduce(s: State, a: Action): State {
  switch (a.kind) {
    case "load":
      return { queue: a.txs, done: [], total: a.txs.length, rank: Object.fromEntries(a.txs.map((t, i) => [t.id, i])) };
    case "applied": {
      // Solo el que está al frente: un segundo toque rápido no clasifica el siguiente sin querer
      const [head, ...rest] = s.queue;
      if (!head || head.id !== a.id) return s;
      return { ...s, queue: rest, done: [...s.done, { tx: head, label: a.label }] };
    }
    case "skip": {
      const [head, ...rest] = s.queue;
      return head ? { ...s, queue: [...rest, head] } : s;
    }
    case "failed": {
      const item = s.done.find((d) => d.tx.id === a.id);
      if (!item) return s;
      return { ...s, queue: [item.tx, ...s.queue], done: s.done.filter((d) => d !== item) };
    }
    case "undone": {
      const last = s.done.at(-1);
      if (!last) return s;
      return { ...s, queue: [last.tx, ...s.queue], done: s.done.slice(0, -1) };
    }
    case "jump": {
      // Se sigue desde ese: después viene el siguiente de la cola y los de delante pasan al final
      const i = s.queue.findIndex((t) => t.id === a.id);
      if (i < 0) return s;
      return { ...s, queue: [...s.queue.slice(i), ...s.queue.slice(0, i)] };
    }
    case "removed": {
      const gone = new Set(a.ids);
      const queue = s.queue.filter((t) => !gone.has(t.id));
      return { ...s, queue, total: s.total - (s.queue.length - queue.length) };
    }
  }
}

/** Los pendientes en orden cronológico, para la lista: saltar o elegir uno no la desordena. */
export function chronological(s: State): Tx[] {
  return [...s.queue].sort((a, b) => (s.rank[a.id] ?? 0) - (s.rank[b.id] ?? 0));
}

export function position(s: State): number {
  return s.done.length + 1;
}

/**
 * Peticiones de clasificación en vuelo, una por movimiento. Un doble toque llega antes del
 * re-render con el mismo movimiento: `start` ignora el segundo envío para que el servidor no
 * reciba dos clasificaciones (y deshacer no revierta solo la última). `wait` deja que deshacer
 * espere a que la suya haya llegado.
 */
export function createInflight() {
  const running = new Map<string, Promise<void>>();
  return {
    start(id: string, send: () => Promise<unknown>): boolean {
      if (running.has(id)) return false;
      const p = send()
        .then(() => undefined)
        .finally(() => running.delete(id));
      running.set(id, p);
      return true;
    },
    async wait(id: string): Promise<void> {
      await running.get(id)?.catch(() => undefined);
    },
  };
}
