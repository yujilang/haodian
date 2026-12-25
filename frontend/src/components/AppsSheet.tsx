import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { AppCandidate, AppInfo, AppValidateResult, RefreshResult, SettingsData } from '../types';

interface Props {
  apps: AppInfo[];
  settings: SettingsData | null;
  onToggle: (id: number) => void;
  onRefreshApp: (id: number) => Promise<RefreshResult>;
  onRefreshAll: () => Promise<unknown>;
  onValidateApp: (name: string) => Promise<AppValidateResult>;
  onCreateApp: (name: string, candidate: AppCandidate) => Promise<{ id: number; message: string }>;
  onSaveSettings: (patch: { auto_refresh_enabled?: boolean; auto_refresh_time?: string }) => Promise<void>;
}

function parseServerDt(s: string | null | undefined): Date | null {
  if (!s) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(s);
  if (!m) return null;
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]));
}

function clockOf(s: string | null | undefined): string {
  const m = /(\d{2}:\d{2})/.exec((s ?? '').slice(11));
  return m ? m[1] : '';
}

function relativeDay(dt: Date | null): string {
  if (!dt) return '';
  const now = new Date();
  const startOf = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((startOf(dt) - startOf(now)) / 86400000);
  const hm = `${String(dt.getHours()).padStart(2, '0')}:${String(dt.getMinutes()).padStart(2, '0')}`;
  if (diff === 0) return `今天 ${hm}`;
  if (diff === 1) return `明天 ${hm}`;
  if (diff === -1) return `昨天 ${hm}`;
  return `${dt.getMonth() + 1}月${dt.getDate()}日 ${hm}`;
}

function sourceLabel(source: string): string {
  if (source === 'catalog+app_store') return '目录 + App Store';
  if (source === 'app_store') return 'App Store';
  if (source === 'catalog') return '内置目录';
  return '核验通过';
}

function confidenceLabel(confidence: string): string {
  if (confidence === 'high') return '名称完全匹配';
  if (confidence === 'medium') return '名称相近，请在下方确认';
  return '已找到候选';
}

function appStatusLine(a: AppInfo): string {
  const active = a.active_count > 0 ? `${a.active_count} 个进行中` : '暂无进行中活动';
  if (!a.last_refreshed_at) return `${active} · 未更新`;
  const flag = a.last_refresh_status === 'partial' ? ' · 部分源不可用' : a.last_refresh_status === 'failed' ? ' · 更新失败' : '';
  return `${active} · ${clockOf(a.last_refreshed_at)} 已更新${flag}`;
}

export default function AppsSheet({
  apps,
  settings,
  onToggle,
  onRefreshApp,
  onRefreshAll,
  onValidateApp,
  onCreateApp,
  onSaveSettings,
}: Props) {
  const enabled = settings?.auto_refresh_enabled ?? true;
  const [timeDraft, setTimeDraft] = useState(settings?.auto_refresh_time ?? '06:00');
  const [savingTime, setSavingTime] = useState(false);
  const [savingSwitch, setSavingSwitch] = useState(false);
  const [refreshing, setRefreshing] = useState<number[]>([]);
  const [refreshingAll, setRefreshingAll] = useState(false);

  const [name, setName] = useState('');
  const [validating, setValidating] = useState(false);
  const [creating, setCreating] = useState(false);
  const [result, setResult] = useState<AppValidateResult | null>(null);
  const [selected, setSelected] = useState(0);
  const [addError, setAddError] = useState('');

  useEffect(() => {
    if (settings) setTimeDraft(settings.auto_refresh_time);
  }, [settings]);

  async function handleRefresh(id: number) {
    if (refreshing.includes(id)) return;
    setRefreshing((prev) => [...prev, id]);
    try {
      await onRefreshApp(id);
    } catch {
      /* 错误已由上层 toast 提示 */
    } finally {
      setRefreshing((prev) => prev.filter((x) => x !== id));
    }
  }

  async function handleRefreshAll() {
    if (refreshingAll) return;
    setRefreshingAll(true);
    try {
      await onRefreshAll();
    } catch {
      /* 错误已由上层 toast 提示 */
    } finally {
      setRefreshingAll(false);
    }
  }

  async function handleToggleAuto() {
    if (savingSwitch) return;
    setSavingSwitch(true);
    try {
      await onSaveSettings({ auto_refresh_enabled: !enabled });
    } catch {
      /* 错误已由上层 toast 提示 */
    } finally {
      setSavingSwitch(false);
    }
  }

  async function handleTimeChange(value: string) {
    if (!value) return;
    if (value === (settings?.auto_refresh_time ?? '')) {
      setTimeDraft(value);
      return;
    }
    setTimeDraft(value);
    setSavingTime(true);
    try {
      await onSaveSettings({ auto_refresh_time: value });
    } catch {
      setTimeDraft(settings?.auto_refresh_time ?? '06:00');
    } finally {
      setSavingTime(false);
    }
  }

  async function handleValidate(e: FormEvent) {
    e.preventDefault();
    const q = name.trim();
    setAddError('');
    if (!q) {
      setResult(null);
      setAddError('先输入要添加的 App 名称，例如：盒马、星巴克');
      return;
    }
    setValidating(true);
    setResult(null);
    try {
      const r = await onValidateApp(q);
      setResult(r);
      setSelected(0);
    } catch (err) {
      setResult(null);
      setAddError(err instanceof Error ? err.message : '核验失败，请稍后重试');
    } finally {
      setValidating(false);
    }
  }

  async function handleCreate() {
    const cand = result?.candidates[selected];
    if (!cand || creating) return;
    setCreating(true);
    setAddError('');
    try {
      const r = await onCreateApp(name.trim() || result?.query || '', cand);
      setName('');
      setResult(null);
      setSelected(0);
      setCreating(false);
      void handleRefresh(r.id);
    } catch (err) {
      setAddError(err instanceof Error ? err.message : '添加失败，请稍后重试');
      setCreating(false);
    }
  }

  const nextDt = parseServerDt(settings?.next_refresh_at);
  const lastAuto = parseServerDt(settings?.last_auto_refresh_at);
  const autoFoot = !enabled
    ? '自动更新已关闭：仍可点每个 App 右侧的「更新」手动拉取。'
    : nextDt
      ? `下次自动更新：${nextDt.getTime() <= Date.now() ? '即将执行…' : relativeDay(nextDt)}${
          lastAuto ? ` · 上次 ${relativeDay(lastAuto)}` : ''
        }`
      : '保存后按设定时间每天自动执行。';

  const cands = result?.candidates ?? [];
  const chosen = cands[selected];
  const existing = result?.existing ?? null;

  return (
    <>
      <div className="sheet-grip" />
      <div className="sheet-scroll">
        <h2 className="sheet-title" style={{ fontSize: 18, marginTop: 8 }}>
          订阅与更新
        </h2>
        <p className="sheet-sum">勾选要跟踪的 App。活动从精选源和公开资讯抽取；自定义 App 会先联网核验再加入。</p>

        <div className="auto-card">
          <div className="auto-row">
            <div className="r-main">
              <div className="r-title">每日自动更新</div>
              <div className="r-sub">到点自动抽取活动并入库</div>
            </div>
            <button
              type="button"
              className={`switch${enabled ? ' on' : ''}`}
              role="switch"
              aria-checked={enabled}
              aria-label="每日自动更新"
              disabled={savingSwitch}
              onClick={() => void handleToggleAuto()}
            >
              <i />
            </button>
          </div>
          <div className="auto-row">
            <div className="r-main">
              <div className="r-title">更新时间</div>
              <div className="r-sub">每天这个点刷新所有已订阅 App</div>
            </div>
            <input
              type="time"
              className="time-input"
              aria-label="自动更新时间"
              value={timeDraft}
              disabled={!enabled || savingTime}
              onChange={(e) => void handleTimeChange(e.target.value)}
            />
          </div>
          <div className="auto-foot">{autoFoot}</div>
        </div>

        <div className="list-head">
          <b>已订阅 App</b>
          <button
            type="button"
            className="mini-btn plain"
            disabled={refreshingAll || apps.length === 0}
            onClick={() => void handleRefreshAll()}
          >
            {refreshingAll ? (
              <>
                <i className="spin" />
                正在更新全部…
              </>
            ) : (
              '全部立即更新'
            )}
          </button>
        </div>

        {apps.map((a) => (
          <div key={a.id} className="app-row">
            <i className="dot lg" style={{ background: a.color }} />
            <div className="r-main">
              <div className="r-title">
                {a.name}
                {a.source === 'custom' ? <span className="mini-tag">自定义</span> : null}
              </div>
              <div className="r-sub">{appStatusLine(a)}</div>
            </div>
            <button
              type="button"
              className="mini-btn"
              disabled={refreshing.includes(a.id)}
              aria-label={`立即更新${a.name}`}
              onClick={() => void handleRefresh(a.id)}
            >
              {refreshing.includes(a.id) ? (
                <>
                  <i className="spin" />
                  更新中
                </>
              ) : (
                '更新'
              )}
            </button>
            <button
              type="button"
              className={`switch${a.enabled ? ' on' : ''}`}
              role="switch"
              aria-checked={a.enabled}
              aria-label={a.name}
              onClick={() => onToggle(a.id)}
            >
              <i />
            </button>
          </div>
        ))}

        <div className="add-zone">
          <div className="list-head">
            <b>添加 App</b>
            <span className="hint">内置目录 + App Store 核验</span>
          </div>
          <p className="r-sub" style={{ margin: '2px 0 0' }}>
            输入 App 名称，后台会拿它去网上搜索核对；找不到真实 App 不会加入。
          </p>
          <form className="add-form" onSubmit={handleValidate}>
            <input
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setAddError('');
              }}
              placeholder="例如：盒马、星巴克、建设银行"
              aria-label="App 名称"
              maxLength={30}
              disabled={validating || creating}
            />
            <button type="submit" className="btn sm dark" disabled={validating || creating || !name.trim()}>
              {validating ? (
                <>
                  <i className="spin" />
                  核验中
                </>
              ) : (
                '核验'
              )}
            </button>
          </form>
          {addError ? <div className="add-error">{addError}</div> : null}

          {result ? (
            <div className={`verify ${result.valid ? 'ok' : 'fail'}`}>
              <div className="verify-head">
                {result.valid ? `✓ 核验通过 · ${confidenceLabel(result.confidence)}` : `✕ 没有找到「${result.query}」`}
              </div>
              {result.valid ? (
                <>
                  <p className="verify-note">{result.note}</p>
                  <div className="cand-list">
                    {cands.map((c, i) => (
                      <button
                        key={`${c.bundle_id || c.name}-${i}`}
                        type="button"
                        className={`cand${i === selected ? ' on' : ''}`}
                        onClick={() => setSelected(i)}
                      >
                        <span className="cand-ic" style={{ background: c.color || '#6B7280' }}>
                          {c.name.slice(0, 1)}
                          {c.icon_url ? (
                            <img
                              src={c.icon_url}
                              alt=""
                              loading="lazy"
                              onError={(e) => {
                                e.currentTarget.style.display = 'none';
                              }}
                            />
                          ) : null}
                        </span>
                        <span className="c-main">
                          <span className="c-name">{c.name}</span>
                          <span className="c-sub">
                            {c.developer || '开发者未知'}
                            {c.genre ? ` · ${c.genre}` : ''} · {sourceLabel(c.source)}
                          </span>
                        </span>
                        {cands.length > 1 ? <i className="c-radio" /> : null}
                      </button>
                    ))}
                  </div>
                  {existing && existing.enabled ? (
                    <p className="verify-note">「{existing.name}」已经在订阅列表里了，直接点列表里的「更新」即可。</p>
                  ) : (
                    <button
                      type="button"
                      className="btn block dark verify-btn"
                      disabled={creating || !chosen}
                      onClick={() => void handleCreate()}
                    >
                      {creating ? '添加中…' : existing ? '重新开启订阅并拉取活动' : '添加并订阅'}
                    </button>
                  )}
                </>
              ) : (
                <p className="verify-note">
                  {result.note}。可以换全称再试，例如「中国建设银行」「盒马」「星巴克」。
                </p>
              )}
            </div>
          ) : null}
        </div>

        <p className="fine">
          公开资讯只收录写明活动期限的条目，宁缺毋滥，不会编造活动。核验来源：内置目录 + App Store 搜索（中国大陆区）。
        </p>
      </div>
    </>
  );
}
