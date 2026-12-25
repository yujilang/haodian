import type { LedgerData, LedgerRecent } from '../types';
import { fmtMoney, md } from '../lib/format';

interface Props {
  ledger: LedgerData | null;
  todayDate: string;
}

export default function LedgerView({ ledger, todayDate }: Props) {
  const head = (
    <header className="page-head">
      <div>
        <div className="eyebrow">只算打过的卡</div>
        <h1>账本</h1>
      </div>
    </header>
  );

  if (!ledger) {
    return (
      <>
        {head}
        <div className="loading">加载中…</div>
      </>
    );
  }

  const max = Math.max(1, ...ledger.days.map((d) => d.amount));

  const groups: { date: string; rows: LedgerRecent[] }[] = [];
  for (const r of ledger.recent) {
    const last = groups[groups.length - 1];
    if (!last || last.date !== r.date) groups.push({ date: r.date, rows: [r] });
    else last.rows.push(r);
  }

  function dayLabel(d: string): string {
    if (d === todayDate) return '今天';
    if (todayDate) {
      const diff = Math.round(
        (new Date(`${todayDate}T00:00:00`).getTime() - new Date(`${d}T00:00:00`).getTime()) / 86400000,
      );
      if (diff === 1) return '昨天';
    }
    return md(d);
  }

  return (
    <>
      {head}
      <section className="hero">
        <div className="hero-top">
          <span className="hero-label">累计到手</span>
          {ledger.avg_hourly ? <span className="hero-pill">平均 {fmtMoney(ledger.avg_hourly)}/时</span> : null}
        </div>
        <div className="hero-num">{fmtMoney(ledger.totals.amount)}</div>
        <div className="hero-meta">
          本周 {fmtMoney(ledger.week)} · 共打卡 {ledger.totals.count} 次
        </div>
      </section>

      <section className="card chart-card">
        <div className="card-head">
          <h3>近 7 天到手</h3>
          <span>本周 {fmtMoney(ledger.week)}</span>
        </div>
        <div className="bars">
          {ledger.days.map((d) => {
            const pct = d.amount > 0 ? Math.max(8, Math.round((d.amount / max) * 100)) : 0;
            return (
              <div key={d.date} className={`bar-col${d.is_today ? ' today' : ''}`}>
                <div className="bar-val">{d.amount > 0 ? fmtMoney(d.amount) : ''}</div>
                <div className="bar-track">
                  {d.amount > 0 ? (
                    <i className="bar-fill" style={{ height: `${pct}%` }} />
                  ) : (
                    <i className="bar-fill zero" style={{ height: '4px' }} />
                  )}
                </div>
                <div className="bar-lab">{d.label}</div>
              </div>
            );
          })}
        </div>
      </section>

      <section className="card list-card">
        <div className="card-head" style={{ marginBottom: 2 }}>
          <h3>打卡明细</h3>
          <span>{ledger.recent.length ? `最近 ${ledger.recent.length} 条` : ''}</span>
        </div>
        {groups.length ? (
          groups.map((g) => (
            <div key={g.date}>
              <div className="day-lbl">{dayLabel(g.date)}</div>
              {g.rows.map((r) => (
                <div key={r.id} className="rec">
                  <i className="dot" style={{ background: r.app_color }} />
                  <div className="r-main">
                    <div className="r-title">{r.title}</div>
                    <div className="r-sub">
                      {r.app_name} · {String(r.created_at).slice(11, 16)}
                    </div>
                  </div>
                  <div className="r-amt">+{fmtMoney(r.amount)}</div>
                </div>
              ))}
            </div>
          ))
        ) : (
          <p className="fine" style={{ margin: '6px 0 12px' }}>
            还没有打卡记录。完成今日计划里的一项，这里就会记上一笔。
          </p>
        )}
      </section>
    </>
  );
}
