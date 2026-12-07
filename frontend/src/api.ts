import type {
  Account, Bank, Category, ClassifyBody, ClassifyResult, EntryBody, EntryResult, HistoryPage, HistoryQuery, HomeData, ImportResult, ManagedCategory, Period, Person,
  ConceptRow, PersonDetail, ReapplyPreview, Rule, RuleBody, SyncResult, Tx, TxDetail,
} from "./types";

const TOKEN_KEY = "finanzas_token";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* sin almacenamiento: no hay nada que borrar */
  }
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      // Un fichero (FormData) lleva su propio Content-Type con el separador: no se pisa
      headers: {
        ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        "X-API-Token": getToken() ?? "",
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError(0, "Sin conexión con el servidor");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      // Ajustes › Bancos: un 409 dice su motivo con un código ({"code": "ya_hoy"})
      else if (typeof body.detail?.code === "string") detail = body.detail.code;
    } catch {
      /* cuerpo no-JSON */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

const post = <T>(path: string, body?: object) =>
  request<T>(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });

export const api = {
  pending: () => request<Tx[]>("/review/pending?limit=1000"),
  categories: () => request<Category[]>("/categories"),
  classify: (id: string, body: ClassifyBody) => post<ClassifyResult>(`/transactions/${id}/classify`, body),
  undo: (id: string) => post<{ event_id: number }>(`/transactions/${id}/undo`),
  applyRulePending: (ruleId: string) => post<{ applied: number }>(`/rules/${ruleId}/apply-pending`),
  persons: () => request<Person[]>("/persons"),
  person: (id: string) => request<PersonDetail>(`/persons/${id}`),
  createPerson: (name: string, alias?: string) => post<{ id: string; name: string }>("/persons", { name, alias }),
  renamePerson: (id: string, name: string) =>
    request<{ id: string; name: string }>(`/persons/${id}`, { method: "PATCH", body: JSON.stringify({ name }) }),
  addAlias: (id: string, alias: string) => post<{ id: string; alias: string }>(`/persons/${id}/aliases`, { alias }),
  removeAlias: (id: string, aliasId: string) => request<void>(`/persons/${id}/aliases/${aliasId}`, { method: "DELETE" }),
  addEntry: (id: string, body: EntryBody) => post<EntryResult>(`/persons/${id}/entries`, body),
  undoEntry: (entryId: string) => post<EntryResult>(`/person-entries/${entryId}/undo`),
  home: (period: Period, day?: string) => request<HomeData>(`/home?period=${period}${day ? `&day=${day}` : ""}`),
  history: (q: HistoryQuery, offset = 0, limit = 50) => {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
    for (const [k, v] of Object.entries(q)) if (v) params.set(k, v);
    return request<HistoryPage>(`/history?${params}`);
  },
  txDetail: (id: string) => request<TxDetail>(`/transactions/${id}/detail`),
  accounts: () => request<Account[]>("/accounts"),
  importFile: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ImportResult>("/import", { method: "POST", body: form });
  },
  rules: () => request<Rule[]>("/rules"),
  ruleConcepts: (q: string) => request<ConceptRow[]>(`/rules/concepts?${new URLSearchParams({ q })}`),
  ruleFits: (concept: string, categoryId: string, amount: string | null) => {
    const params = new URLSearchParams({ concept, category_id: categoryId });
    if (amount) params.set("amount", amount);
    return request<{ count: number }>(`/rules/fits?${params}`);
  },
  createRule: (body: RuleBody) => post<{ id: string }>("/rules", body),
  patchRule: (id: string, body: RuleBody) => request<{ ok: boolean }>(`/rules/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  reapplyPreview: (id: string) => request<ReapplyPreview>(`/rules/${id}/reapply`),
  reapply: (id: string, includeManual: boolean) =>
    post<{ bulk_id: string; changed: number }>(`/rules/${id}/reapply`, { include_manual: includeManual }),
  undoBulk: (bulkId: string) => post<{ undone: number; skipped: number }>(`/bulk-changes/${bulkId}/undo`),
  manageCategories: () => request<ManagedCategory[]>("/categories/manage"),
  createCategory: (body: { name: string; kind: "expense" | "income"; color: string; icon: string }) => post<{ id: string }>("/categories", body),
  patchCategory: (id: string, body: { name?: string; color?: string; icon?: string; active?: true }) =>
    request<{ ok: boolean }>(`/categories/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  /** Desactiva y, en la misma operación, guarda lo que se cambió en la hoja: si algo no vale, no se guarda nada. */
  deactivateCategory: (id: string, targetId: string | null, changes: { name?: string; color?: string; icon?: string } = {}) =>
    post<{ bulk_id: string; movements: number; rules: number; entries: number }>(`/categories/${id}/deactivate`, {
      ...changes,
      ...(targetId && { target_id: targetId }),
    }),
  banks: () => request<Bank[]>("/banks"),
  syncOn: (account: string) => post<{ api_from: string }>(`/banks/${account}/sync-on`),
  syncOff: (account: string) => post<{ csv_from: string | null }>(`/banks/${account}/sync-off`),
  syncNow: (account: string) => post<SyncResult>(`/banks/${account}/sync`),
  reauth: (account: string) => post<{ url: string }>(`/banks/${account}/reauth`),
  bankCallback: (code: string, state: string) => post<{ account: string; consent_until: string }>("/banks/callback", { code, state }),
};
