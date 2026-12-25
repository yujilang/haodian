import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { api } from './api';
import type {
  ActivityDetail,
  AppCandidate,
  AppInfo,
  FeedbackResult,
  FilterKey,
  LedgerData,
  LibraryData,
  SettingsData,
  TabKey,
  TodayData,
  TodayItem,
} from './types';
import TodayView from './components/TodayView';
import LibraryView from './components/LibraryView';
import LedgerView from './components/LedgerView';
import ActivityDetailSheet from './components/ActivityDetailSheet';
import AmountSheet from './components/AmountSheet';
import AppsSheet from './components/AppsSheet';
import { GridIcon, LedgerTabIcon, StatusBarIcons, TodayTabIcon } from './components/Icons';

type SheetState =
  | { kind: 'detail'; id: number; data: ActivityDetail | null }
  | { kind: 'amount'; item: TodayItem }
  | { kind: 'apps' };

function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : '出了点问题';
}

function clockText(): string {
  const d = new Date();
  return `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
}

export default function App() {
  const [tab, setTab] = useState<TabKey>('today');
  const [today, setToday] = useState<TodayData | null>(null);
  const [apps, setApps] = useState<AppInfo[]>([]);
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [library, setLibrary] = useState<LibraryData | null>(null);
  const [ledger, setLedger] = useState<LedgerData | null>(null);
  const [filter, setFilter] = useState<FilterKey>('all');
  const [loadError, setLoadError] = useState('');
  const [clock, setClock] = useState(clockText);
  const [toast, setToast] = useState({ message: '', show: false });
  const [sheet, setSheet] = useState<SheetState | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);

  const busyRef = useRef(false);
  const viewRef = useRef<HTMLElement | null>(null);
  const toastTimer = useRef<number | undefined>(undefined);
  const rafRef = useRef<number[]>([]);

  /* ---------------- 初始化 ---------------- */

  useEffect(() => {
    const timer = window.setInterval(() => setClock(clockText()), 15000);
    void (async () => {
      try {
        const [t, a, s] = await Promise.all([api.today(), api.apps(), api.settings()]);
        setToday(t);
        setApps(a);
        setSettings(s);
      } catch (e) {
        setLoadError(errorMessage(e));
      }
    })();
    return () => {
      window.clearInterval(timer);
      window.clearTimeout(toastTimer.current);
    };
  }, []);

  /* ---------------- toast 与弹层 ---------------- */

  function showToast(msg: string) {
    setToast({ message: msg, show: true });
    window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast((t) => ({ ...t, show: false })), 2200);
  }

  function showSheet(next: SheetState) {
    rafRef.current.forEach((id) => cancelAnimationFrame(id));
    setSheet(next);
    setSheetOpen(false);
    const r1 = requestAnimationFrame(() => {
      const r2 = requestAnimationFrame(() => setSheetOpen(true));
      rafRef.current = [r2];
    });
    rafRef.current = [r1];
  }

  function closeSheet() {
    rafRef.current.forEach((id) => cancelAnimationFrame(id));
    rafRef.current = [];
    setSheet(null);
    setSheetOpen(false);
  }

  /* ---------------- 数据加载 ---------------- */

  async function reloadTodayAndLibrary(): Promise<void> {
    const [t, l] = await Promise.all([api.today(), api.activities(filter)]);
    setToday(t);
    setLibrary(l);
  }

  /** 订阅、设置或活动库变更后，统一刷新所有核心数据。 */
  async function reloadCore(): Promise<void> {
    const [t, a, l, s] = await Promise.all([api.today(), api.apps(), api.activities(filter), api.settings()]);
    setToday(t);
    setApps(a);
    setLibrary(l);
    setSettings(s);
  }

  async function switchTab(nextTab: TabKey, nextFilter?: FilterKey) {
    const f = nextFilter ?? filter;
    if (nextFilter) setFilter(nextFilter);
    setTab(nextTab);
    if (viewRef.current) viewRef.current.scrollTop = 0;
    try {
      if (nextTab === 'today') {
        setToday(await api.today());
      } else if (nextTab === 'library') {
        setLibrary(await api.activities(f));
        setApps(await api.apps());
      } else {
        setLedger(await api.ledger());
      }
    } catch (e) {
      showToast(errorMessage(e));
    }
  }

  function changeFilter(key: FilterKey) {
    setFilter(key);
    api
      .activities(key)
      .then(setLibrary)
      .catch((e) => showToast(errorMessage(e)));
  }

  /* ---------------- 业务动作 ---------------- */

  async function openDetail(id: number) {
    showSheet({ kind: 'detail', id, data: null });
    try {
      const d = await api.activity(id);
      setSheet((prev) => (prev && prev.kind === 'detail' && prev.id === id ? { ...prev, data: d } : prev));
    } catch (e) {
      showToast(errorMessage(e));
      closeSheet();
    }
  }

  async function addPlan(id: number) {
    if (busyRef.current) return;
    busyRef.current = true;
    try {
      const r = await api.addPlan(Number(id));
      showToast(r.message || '已加入计划');
      closeSheet();
      await reloadTodayAndLibrary();
    } catch (e) {
      showToast(errorMessage(e));
    } finally {
      busyRef.current = false;
    }
  }

  async function removePlan(id: number) {
    if (busyRef.current) return;
    busyRef.current = true;
    try {
      const r = await api.removePlan(Number(id));
      showToast(r.message || '已移出计划');
      closeSheet();
      await reloadTodayAndLibrary();
    } catch (e) {
      showToast(errorMessage(e));
    } finally {
      busyRef.current = false;
    }
  }

  async function doCheckin(itemId: number, amount?: number) {
    if (busyRef.current) return;
    busyRef.current = true;
    try {
      const payload = amount === undefined ? {} : { amount: Number(amount) };
      const r = await api.checkin(Number(itemId), payload);
      showToast(r.message || '已打卡');
      closeSheet();
      const [t, l] = await Promise.all([api.today(), api.activities(filter)]);
      setToday(t);
      setLibrary(l);
      if (tab === 'ledger') setLedger(await api.ledger());
    } catch (e) {
      showToast(errorMessage(e));
    } finally {
      busyRef.current = false;
    }
  }

  function onCheck(item: TodayItem) {
    if (item.estimate > 0 && item.reward_min !== item.reward_max) {
      showSheet({ kind: 'amount', item });
      return;
    }
    void doCheckin(item.item_id, undefined);
  }

  async function sendFeedback(id: number, result: FeedbackResult) {
    try {
      const r = await api.feedback(id, result);
      showToast(r.message || '已反馈');
      await reloadTodayAndLibrary();
      const d = await api.activity(id);
      setSheet((prev) => (prev && prev.kind === 'detail' && prev.id === id ? { ...prev, data: d } : prev));
    } catch (e) {
      showToast(errorMessage(e));
    }
  }

  async function toggleApp(id: number) {
    const app = apps.find((a) => a.id === Number(id));
    if (!app) return;
    try {
      await api.patchApp(app.id, !app.enabled);
      const [appsList, t, l] = await Promise.all([api.apps(), api.today(), api.activities(filter)]);
      setApps(appsList);
      setToday(t);
      setLibrary(l);
    } catch (e) {
      showToast(errorMessage(e));
    }
  }

  /* ---------------- 更新设置 / 添加 App / 手动更新 ---------------- */

  async function saveSettings(patch: { auto_refresh_enabled?: boolean; auto_refresh_time?: string }) {
    try {
      const s = await api.updateSettings(patch);
      setSettings(s);
      if (patch.auto_refresh_time) showToast(`已设置每天 ${s.auto_refresh_time} 自动更新`);
      else if (patch.auto_refresh_enabled === true) showToast(`已开启每日自动更新（${s.auto_refresh_time}）`);
      else if (patch.auto_refresh_enabled === false) showToast('已关闭每日自动更新');
    } catch (e) {
      showToast(errorMessage(e));
      throw e;
    }
  }

  function validateApp(name: string) {
    return api.validateApp(name);
  }

  async function createApp(name: string, candidate: AppCandidate) {
    try {
      const r = await api.createApp(name, candidate);
      showToast(r.message);
      await reloadCore();
      return { id: r.id, message: r.message };
    } catch (e) {
      showToast(errorMessage(e));
      throw e;
    }
  }

  async function refreshApp(id: number) {
    try {
      const r = await api.refreshApp(id);
      showToast(r.message);
      await reloadCore();
      return r;
    } catch (e) {
      showToast(errorMessage(e));
      throw e;
    }
  }

  async function refreshAllApps() {
    try {
      const r = await api.refreshAll();
      showToast(r.message);
      await reloadCore();
      return r;
    } catch (e) {
      showToast(errorMessage(e));
      throw e;
    }
  }

  function goToday() {
    closeSheet();
    if (tab !== 'today') void switchTab('today');
  }

  function goLibrary() {
    void switchTab('library', 'all');
  }

  function openUpdates() {
    const u = today?.updates;
    const f: FilterKey = u?.new ? 'new' : u?.ending ? 'ending' : 'all';
    void switchTab('library', f);
  }

  /* ---------------- 渲染 ---------------- */

  const tabButtons: { key: TabKey; label: string; icon: ReactNode; ghost?: boolean }[] = [
    { key: 'today', label: '今日', icon: <TodayTabIcon /> },
    { key: 'library', label: '羊毛库', icon: <GridIcon /> },
    { key: 'ledger', label: '账本', icon: <LedgerTabIcon /> },
  ];

  return (
    <div className="stage">
      <div className="device">
        <div className="screen">
          <div className="statusbar">
            <span>{clock}</span>
            <StatusBarIcons />
          </div>

          <main className="view" ref={viewRef}>
            {tab === 'today' && (
              <TodayView
                today={today}
                loadError={loadError}
                onOpenDetail={openDetail}
                onCheck={onCheck}
                onOpenUpdates={openUpdates}
                onGoLibrary={goLibrary}
                onOpenSubs={() => showSheet({ kind: 'apps' })}
              />
            )}
            {tab === 'library' && (
              <LibraryView
                library={library}
                apps={apps}
                settings={settings}
                onOpenDetail={openDetail}
                onAdd={addPlan}
                onOpenSubs={() => showSheet({ kind: 'apps' })}
                onFilter={changeFilter}
              />
            )}
            {tab === 'ledger' && <LedgerView ledger={ledger} todayDate={today?.date ?? ''} />}
          </main>

          <nav className="tabbar" aria-label="主导航">
            {tabButtons.map((b) => (
              <button
                key={b.key}
                type="button"
                className={tab === b.key ? 'on' : ''}
                onClick={() => {
                  if (b.key !== tab) void switchTab(b.key);
                }}
              >
                {b.icon}
                <span>{b.label}</span>
              </button>
            ))}
          </nav>

          <div id="toast" role="status" aria-live="polite" className={toast.show ? 'show' : ''}>
            {toast.message}
          </div>

          <div id="sheet-root" className={sheetOpen ? 'open' : ''}>
            {sheet ? (
              <>
                <div className="backdrop" onClick={closeSheet} />
                <section className="sheet" role="dialog" aria-modal="true">
                  {sheet.kind === 'detail' && (
                    <ActivityDetailSheet
                      detail={sheet.data}
                      onClose={closeSheet}
                      onAdd={addPlan}
                      onRemove={removePlan}
                      onGoToday={goToday}
                      onFeedback={sendFeedback}
                    />
                  )}
                  {sheet.kind === 'amount' && <AmountSheet item={sheet.item} onConfirm={doCheckin} />}
                  {sheet.kind === 'apps' && (
                    <AppsSheet
                      apps={apps}
                      settings={settings}
                      onToggle={toggleApp}
                      onRefreshApp={refreshApp}
                      onRefreshAll={refreshAllApps}
                      onValidateApp={validateApp}
                      onCreateApp={createApp}
                      onSaveSettings={saveSettings}
                    />
                  )}
                </section>
              </>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
