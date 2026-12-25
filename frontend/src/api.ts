import type {
  ActivityDetail,
  AppCandidate,
  AppInfo,
  AppValidateResult,
  CheckinResponse,
  CreateAppResponse,
  FeedbackResponse,
  IngestResponse,
  LedgerData,
  LibraryData,
  PlanResponse,
  RefreshAllResult,
  RefreshResult,
  SettingsData,
  TodayData,
} from './types';

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    cache: 'no-store',
    ...options,
  });
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const message =
      data && typeof data === 'object' && 'error' in data && typeof (data as { error: unknown }).error === 'string'
        ? (data as { error: string }).error
        : `请求失败（${res.status}）`;
    throw new ApiError(res.status, message);
  }
  return data as T;
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, { method: 'POST', body: JSON.stringify(body ?? {}) });
}

export const api = {
  today: () => request<TodayData>('/api/today'),

  apps: () => request<{ apps: AppInfo[] }>('/api/apps').then((r) => r.apps),

  patchApp: (id: number, enabled: boolean) =>
    request<{ ok: boolean; id: number; enabled: boolean }>(`/api/apps/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled }),
    }),

  // 拿用户输入的 App 名去内置目录 + App Store 核验（不写库）
  validateApp: (name: string) => post<AppValidateResult>('/api/apps/validate', { name }),

  // 添加自定义订阅 App（后端会再次核验）
  createApp: (name: string, candidate?: AppCandidate) =>
    post<CreateAppResponse>('/api/apps', candidate ? { name, candidate } : { name }),

  // 立即刷新单个 / 全部已订阅 App 的活动
  refreshApp: (id: number) => post<RefreshResult>(`/api/apps/${id}/refresh`),

  refreshAll: () => post<RefreshAllResult>('/api/apps/refresh'),

  // 每日自动更新的开关与时间
  settings: () => request<SettingsData>('/api/settings'),

  updateSettings: (patch: { auto_refresh_enabled?: boolean; auto_refresh_time?: string }) =>
    request<SettingsData>('/api/settings', { method: 'PUT', body: JSON.stringify(patch) }),

  activities: (filter: string) => request<LibraryData>(`/api/activities?filter=${encodeURIComponent(filter)}`),

  activity: (id: number) => request<ActivityDetail>(`/api/activities/${id}`),

  addPlan: (activityId: number) => post<PlanResponse>('/api/plans', { activity_id: activityId }),

  removePlan: (activityId: number) => post<PlanResponse>('/api/plans/remove', { activity_id: activityId }),

  checkin: (itemId: number, payload: { amount?: number }) =>
    post<CheckinResponse>(`/api/plan-items/${itemId}/checkin`, payload),

  skip: (itemId: number) => post<{ ok: boolean; message: string }>(`/api/plan-items/${itemId}/skip`),

  feedback: (activityId: number, result: string) =>
    post<FeedbackResponse>('/api/feedback', { activity_id: activityId, result }),

  ledger: () => request<LedgerData>('/api/ledger'),

  // 供脚本 / 调试使用：批量入库公开活动
  ingest: (source: string, activities: Record<string, unknown>[]) =>
    post<IngestResponse>('/api/ingest', { source, activities }),
};
