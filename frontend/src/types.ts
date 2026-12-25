export type TabKey = 'today' | 'library' | 'ledger';
export type FilterKey = 'all' | 'new' | 'ending' | 'free';
export type FeedbackResult = 'got' | 'no_entry' | 'ended' | 'changed';
export type DeadlineClass = 'gray' | 'red' | 'amber';

export interface ActivityBase {
  id: number;
  app_id: number;
  app_slug: string;
  app_name: string;
  app_color: string;
  title: string;
  category: string;
  cadence: string;
  weekday: number | null;
  cadence_label: string;
  summary: string;
  reward_desc: string;
  reward_min: number;
  reward_max: number;
  is_capped: boolean;
  estimate: number;
  hourly: number | null;
  est_minutes: number;
  requires_spend: boolean;
  min_spend: number;
  requires_nfc: boolean;
  requires_signup: boolean;
  requires_invite: boolean;
  region: string;
  start_at: string;
  end_at: string;
  source_name: string;
  source_url: string;
  status: 'active' | 'ended' | string;
  days_left: number;
  is_new: boolean;
  ending_soon: boolean;
  in_plan: boolean;
  plan_id: number | null;
  published_at: string;
}

export interface TodayItem extends ActivityBase {
  item_id: number;
  state: 'todo' | 'done' | 'skipped' | 'expired';
  actual_amount: number | null;
}

export interface TodayData {
  date: string;
  month_day: string;
  weekday_label: string;
  items: {
    must: TodayItem[];
    extra: TodayItem[];
    done: TodayItem[];
  };
  summary: {
    count: number;
    done_count: number;
    earned: number;
    estimate: number;
    minutes: number;
    progress: number;
  };
  updates: {
    new: number;
    ending: number;
  };
}

export interface AppInfo {
  id: number;
  slug: string;
  name: string;
  color: string;
  enabled: boolean;
  sort: number;
  source: string;
  bundle_id: string;
  developer: string;
  icon_url: string;
  last_refreshed_at: string | null;
  last_refresh_note: string;
  last_refresh_status: string;
  active_count: number;
}

export interface SettingsData {
  auto_refresh_enabled: boolean;
  auto_refresh_time: string;
  last_auto_refresh_at: string | null;
  next_refresh_at: string | null;
}

export interface AppCandidate {
  name: string;
  title: string;
  developer: string;
  bundle_id: string;
  icon_url: string;
  genre: string;
  track_url: string;
  rating_count: number;
  source: string;
  color: string;
  score: number;
}

export interface AppValidateResult {
  query: string;
  valid: boolean;
  confidence: string;
  best: AppCandidate | null;
  candidates: AppCandidate[];
  checked: string[];
  store_available: boolean;
  existing: { id: number; name: string; enabled: boolean } | null;
  note: string;
}

export interface RefreshSource {
  name: string;
  kind: string;
  fetched: number;
  accepted: number;
  note: string;
  failed: boolean;
}

export interface RefreshResult {
  ok: boolean;
  app_id: number;
  app_name: string;
  trigger: string;
  added: number;
  updated: number;
  expired: number;
  failed: number;
  web_accepted: number;
  total_active: number;
  status: string;
  note: string;
  sources: RefreshSource[];
  message: string;
  refreshed_at: string;
}

export interface RefreshAllResult {
  ok: boolean;
  trigger: string;
  count: number;
  added: number;
  updated: number;
  expired: number;
  apps: RefreshResult[];
  message: string;
  refreshed_at: string;
}

export interface CreateAppResponse {
  ok: boolean;
  existing: boolean;
  id: number;
  app: AppInfo;
  message: string;
}

export interface LibraryData {
  items: ActivityBase[];
  counts: Record<FilterKey, number>;
  filter: FilterKey;
}

export interface ActivityDetail extends ActivityBase {
  steps: string[];
  feedbacks: Record<FeedbackResult, number>;
  last_feedback: { result: string; created_at: string } | null;
}

export interface LedgerDay {
  date: string;
  label: string;
  amount: number;
  count: number;
  is_today: boolean;
}

export interface LedgerRecent {
  id: number;
  date: string;
  amount: number;
  created_at: string;
  title: string;
  app_name: string;
  app_color: string;
}

export interface LedgerData {
  totals: { amount: number; count: number };
  week: number;
  avg_hourly: number | null;
  days: LedgerDay[];
  recent: LedgerRecent[];
  range: { start: string; end: string };
}

export interface FeedbackResponse {
  ok: boolean;
  message: string;
}

export interface PlanResponse {
  ok: boolean;
  message: string;
  created?: number;
}

export interface CheckinResponse {
  ok: boolean;
  amount: number;
  message: string;
}

export interface IngestResponse {
  ok: boolean;
  added: number;
  updated: number;
  failed: number;
  errors: { title: string; error: string }[];
}
