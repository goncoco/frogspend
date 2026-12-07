export type TxType = "expense" | "income" | "transfer";

export interface Hint {
  seen: number;
  last_type: TxType | null;
  last_category_id: string | null;
  last_is_refund: boolean;
}

/** Un pendiente tal y como lo devuelve GET /review/pending. */
export interface Tx {
  id: string;
  account: string;
  booked_at: string;
  booked_time: string | null;
  /** El día en que pagaste si el banco lo da aparte (Revolut); las cuentas van por booked_at. */
  paid_on: string | null;
  amount_eur: string;
  description_raw: string;
  /** Concepto limpio y en mayúsculas: la clave de la pista y de las reglas exactas. */
  concept: string;
  title: string | null;
  counterparty: string | null;
  type: TxType;
  transfer_group: string | null;
  hint: Hint | null;
  /** Hay una regla para este concepto, pero con otro importe (en positivo: «2.99»). */
  rule_amount_mismatch?: string | null;
  /** Bizum o transferencia: la tarjeta enseña los botones de persona (§6.3). */
  person_like: boolean;
  /** Persona cuyo nombre del banco encaja con la contraparte. Solo se resalta. */
  person_hint: string | null;
}

/** Color e icono elegidos para una categoría (paso 6b-2). Nunca salen del nombre. */
export interface CategoryLook {
  color: string;
  icon: string;
}

export interface Category extends CategoryLook {
  id: string;
  /** Clave fija: «otros» es Otros aunque se renombre. */
  key: string;
  name: string;
  kind: "expense" | "income";
  position: number;
}

/** Una categoría en Ajustes › Categorías: también las desactivadas, con lo que tiene (GET /categories/manage). */
export interface ManagedCategory extends Category {
  active: boolean;
  movements: number;
  rules: number;
  entries: number;
}

export interface ClassifyBody {
  type: TxType;
  category_id: string | null;
  is_exceptional: boolean;
  is_refund: boolean;
  rule?: { with_amount: boolean };
  allocations?: AllocationBody[];
}

/** Fila de persona al clasificar. El importe va en positivo; una persona nueva va por nombre. */
export interface AllocationBody {
  kind: "owed" | "invited" | "person_payment";
  amount: string;
  person_id?: string;
  person_name?: string;
}

/** Clasificación de un movimiento con nombres: la de hoy o la de un evento (GET /history, /detail). */
export interface StatePerson {
  id: string;
  name: string;
  kind: "owed" | "invited" | "person_payment";
  amount: string;
}

export interface TxState {
  status: "pending" | "classified";
  type: TxType;
  category_id: string | null;
  category: string | null;
  category_look: CategoryLook | null;
  is_exceptional: boolean;
  is_refund: boolean;
  persons: StatePerson[];
}

export interface ClassifyResult {
  event_id: number;
  rule_id: string | null;
  rule_matches_pending: number;
  alias_learned: string | null;
  persons_created: { id: string; name: string }[];
}

/** Saldo: positivo = te debe, negativo = le debes. */
export interface Person {
  id: string;
  name: string;
  balance: string;
  /** Nombres del banco: también sirven para buscarla en el selector. */
  aliases: string[];
  last: { label: string; date: string } | null;
}

export type TimelineKind = "owed" | "invited" | "person_payment" | "adjustment" | "paid_for_me" | "forgiven" | "treated";

export interface TimelineItem {
  date: string;
  label: string;
  kind: TimelineKind;
  /** Efecto sobre el saldo; en "invited", lo invitado. */
  amount: string;
  category: string | null;
  category_look: CategoryLook | null;
  entry_id: string | null;
  transaction_id: string | null;
}

export interface PersonDetail {
  id: string;
  name: string;
  balance: string;
  aliases: { id: string; alias: string }[];
  invited: { month: string; year: string; total: string };
  timeline: TimelineItem[];
}

export interface EntryBody {
  kind: "adjustment" | "paid_for_me" | "forgiven" | "treated";
  amount?: string;
  target?: string;
  category_id?: string;
  note?: string;
}

export interface EntryResult {
  entry_id: string;
  balance: string;
  category?: string | null;
  category_look?: CategoryLook | null;
}

export type Period = "week" | "month" | "year" | "total";

/** Importes de /home: cadenas con dos decimales, gasto en positivo. */
export interface HomeFigures {
  normal: string;
  exceptional: string;
  spending: string;
  income: string;
  saving: string;
}

export interface HomeCategory extends CategoryLook {
  id: string;
  name: string;
  normal: string;
  exceptional: string;
  total: string;
}

export interface HomeSummary extends HomeFigures {
  pending: { count: number; out: string; in: string };
  categories: HomeCategory[];
}

export interface HomeCompare extends HomeFigures {
  from: string;
  to: string;
  pending_count: number;
}

export interface HomeMonth {
  month: string; // "2026-03"
  normal: string;
  exceptional: string;
  saving: string;
  pending_count: number;
}

export interface HomeData {
  period: Period;
  from: string;
  to: string;
  is_current: boolean;
  first_day: string;
  summary: HomeSummary;
  compare: HomeCompare | null;
  months: HomeMonth[] | null;
}

/** Lo que Inicio pasa al Historial al tocar una barra: el periodo de las barras (un mes elegido en Año es `month`). */
export interface HistoryFilter {
  /** Id de la categoría de la barra que se tocó (nunca su nombre). */
  category: string;
  period: Period;
  from: string;
  to: string;
  label: string;
}

export type HistoryPeriod = "all" | "week" | "month" | "year";

/** Filtros de GET /history. `category` es un id o "transfer"; `origin`, "user" o "rule:<id>". */
export interface HistoryQuery {
  period: HistoryPeriod;
  day?: string;
  category?: string;
  account?: string;
  person?: string;
  origin?: string;
  q?: string;
}

export interface HistoryOrigin {
  actor: "user" | "rule" | "import";
  rule_id: string | null;
  rule_value: string | null;
  /** Solo en la ficha: cuándo se puso lo que se ve hoy (null si viene del import). */
  at?: string | null;
}

export interface HistoryItem {
  id: string;
  booked_at: string;
  booked_time: string | null;
  /** El día en que pagaste si el banco lo da aparte (Revolut); las cuentas van por booked_at. */
  paid_on: string | null;
  account: string;
  amount_eur: string;
  description_raw: string;
  concept: string;
  title: string | null;
  counterparty: string | null;
  state: TxState;
  /** Tu parte, en positivo. */
  mine: string;
  origin: HistoryOrigin;
}

export interface HistoryPage {
  period: HistoryPeriod;
  from: string | null;
  to: string | null;
  first_day: string;
  is_current: boolean;
  total: number;
  items: HistoryItem[];
}

/** GET /transactions/{id}/detail */
export interface TxDetailTx extends HistoryItem {
  status: "pending" | "classified";
  type: TxType;
  person_like: boolean;
  person_hint: string | null;
  transfer_group: string | null;
}

export interface TxEvent {
  id: number;
  at: string;
  kind: "import" | "user" | "rule" | "undo";
  /** Viene de una operación en bloque: Reaplicar, desactivar una categoría o su deshacer. */
  reason: "reapply" | "deactivate" | "undo_bulk" | null;
  /** Con `reason="deactivate"`: el nombre de hoy de la categoría desactivada. */
  reason_category: string | null;
  rule_value: string | null;
  file_name: string | null;
  before: TxState | null;
  after: TxState;
}

export interface TxDetail {
  tx: TxDetailTx;
  events: TxEvent[];
}

/** POST /import: lo que ha hecho `run_import` con el fichero. */
export interface ImportResult {
  batch_id: string;
  source: string;
  rows_in_file: number;
  imported: number;
  skipped_duplicates: number;
  skipped_other_channel: number;
  time_backfilled: number;
  transfers_paired: number;
  by_rule: number;
  pending: number;
}

export interface Account {
  name: string;
  last_booked_at: string | null;
}

/** Ajustes › Bancos (paso 7a): el sync de una cuenta. Fechas AAAA-MM-DD. */
export interface Bank {
  account: string;
  sync_on: boolean;
  api_from: string | null;
  last_csv_day: string | null;
  consent_until: string | null;
  last_run: { date: string; ok: boolean; error: SyncError | null; imported: number } | null;
  failing_days: number;
  synced_today: boolean;
  enable_from: string | null;
  enable_block: ({ code: "hueco" | "csv_hoy" | "sin_permiso" | "sin_movimientos" | "ya_encendido" } & Record<string, string>) | null;
  /** Desde qué día volvería el CSV al apagar; null = se deshace el encendido. */
  off_from: string | null;
}

export type SyncError = "limite" | "permiso" | "formato" | "red" | "paginas" | "hueco" | "otro";

export interface SyncResult {
  ok: boolean;
  error: SyncError | null;
  imported: number;
  pending: number;
}

/** Una regla de Ajustes › Reglas: concepto exacto e importe opcional (en positivo). */
export interface Rule {
  id: string;
  concept: string;
  /** false solo en reglas «contiene» antiguas, que ya no se pueden crear. */
  exact: boolean;
  amount: string | null;
  category_id: string;
  category: string;
  category_look: CategoryLook;
  active: boolean;
  /** Clasificados cuyo origen hoy es esta regla. */
  count: number;
}

/** Un concepto de tus movimientos, para elegirlo al crear una regla. */
export interface ConceptRow {
  concept: string;
  count: number;
  /** El importe más frecuente, en positivo. */
  amount: string;
  kind: "expense" | "income";
  last_category: string | null;
  last_category_look: CategoryLook | null;
  has_rule: boolean;
}

export interface RuleBody {
  concept?: string;
  amount?: string | null;
  category_id?: string;
  active?: boolean;
}

/** Lo que cambiaría Reaplicar (variante A). */
export interface ReapplyPreview {
  by_rule: number;
  by_category: { category: string; count: number }[];
  manual: { id: string; booked_at: string; category: string; split: boolean }[];
  never: number;
  same: number;
  other: number;
  /** Con el concepto de la regla pero del otro signo (un ingreso en una regla de gasto). */
  other_sign: number;
  /** El signo de la regla: el de su categoría. */
  kind: "expense" | "income";
}
