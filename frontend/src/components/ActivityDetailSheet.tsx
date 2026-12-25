import type { ActivityDetail, FeedbackResult } from '../types';
import { deadlineLabel, FB_LABEL, FEEDBACK_OPTIONS, fmtMin, fmtMoney, md } from '../lib/format';
import { CloseIcon } from './Icons';

interface Props {
  detail: ActivityDetail | null;
  onClose: () => void;
  onAdd: (id: number) => void;
  onRemove: (id: number) => void;
  onGoToday: () => void;
  onFeedback: (id: number, result: FeedbackResult) => void;
}

const WEEKDAY_CHARS = ['日', '一', '二', '三', '四', '五', '六'];

export default function ActivityDetailSheet({ detail, onClose, onAdd, onRemove, onGoToday, onFeedback }: Props) {
  if (!detail) {
    return (
      <>
        <div className="sheet-grip" />
        <div className="sheet-scroll" style={{ padding: '26px 18px' }}>
          <p className="fine">正在读取活动…</p>
        </div>
      </>
    );
  }

  const d = detail;
  const ended = d.status !== 'active';
  const dl = deadlineLabel(d);
  const steps = d.steps && d.steps.length ? d.steps : ['按活动页说明操作'];
  const period = `${md(d.start_at)} – ${md(d.end_at)}`;
  const cadenceNote =
    d.cadence === 'daily' ? '每天可做' : d.cadence === 'weekly' ? `每周${WEEKDAY_CHARS[d.weekday ?? 0] || ''}可做` : '限时一次';

  const rewardText =
    d.estimate > 0 ? `至高 ${fmtMoney(d.reward_max)}` : d.reward_max > 0 ? `最高 ${fmtMoney(d.reward_max)}` : '看运气';

  return (
    <>
      <div className="sheet-grip" />
      <div className="sheet-scroll">
        <div className="sheet-head">
          <span className="app-tag">
            <i className="dot" style={{ background: d.app_color }} />
            {d.app_name}
          </span>
          <span className="cadence">{d.cadence_label}</span>
          {d.is_new && !ended ? <span className="badge new">新</span> : null}
          <span className={`deadline ${dl.cls}`} style={{ fontWeight: 600 }}>
            {dl.text}
          </span>
          <button type="button" className="icon-btn" aria-label="关闭" onClick={onClose}>
            <CloseIcon />
          </button>
        </div>
        <h2 className="sheet-title">{d.title}</h2>
        <p className="sheet-sum">{d.summary}</p>

        <div className="stats">
          <div className="stat">
            <span className="stat-k">时薪</span>
            <span className="stat-v">{d.hourly ? `≈ ${fmtMoney(d.hourly)}` : '—'}</span>
          </div>
          <div className="stat">
            <span className="stat-k">每次耗时</span>
            <span className="stat-v">{fmtMin(d.est_minutes) || '—'}</span>
          </div>
          <div className="stat">
            <span className="stat-k">奖励</span>
            <span className="stat-v">{rewardText}</span>
          </div>
        </div>

        {d.requires_spend ? (
          <div className="notice">
            <b>先算一下值不值</b>
            <span>
              这是券类 / 首购类活动，要下单才能用
              {d.min_spend > 0 ? `，回本还得再花 ${fmtMoney(d.min_spend)}` : ''}。本来就要买再领，别为它凑单。
            </span>
          </div>
        ) : null}

        <h4 className="section-lbl">怎么做</h4>
        <ol className="steps">
          {steps.map((s, i) => (
            <li key={i}>
              <span className="n">{i + 1}</span>
              <span>{s}</span>
            </li>
          ))}
        </ol>

        <div className="kv" style={{ marginTop: 14 }}>
          <span>有效期</span>
          <span>
            {period} · {cadenceNote}
          </span>
        </div>
        <div className="kv">
          <span>奖励</span>
          <span>{d.reward_desc}</span>
        </div>
        <div className="kv">
          <span>来源</span>
          <span>
            {d.source_name}
            {d.source_url ? (
              <>
                {' '}
                <a href={d.source_url} target="_blank" rel="noopener noreferrer">
                  原文 ↗
                </a>
              </>
            ) : null}
          </span>
        </div>
        <p className="fine">信息来自公开渠道，具体资格与金额以 App 内实际展示为准。反馈会修正这个活动的排序。</p>

        <h4 className="section-lbl">
          现在还能领吗？<span className="hint">点一下，帮所有人校准</span>
        </h4>
        <div className="fb-row">
          {FEEDBACK_OPTIONS.map((o) => (
            <button key={o.result} type="button" className="fb" onClick={() => onFeedback(d.id, o.result)}>
              {o.label}
            </button>
          ))}
        </div>
        {d.last_feedback ? (
          <p className="fine">
            上次反馈：{FB_LABEL[d.last_feedback.result] || d.last_feedback.result}（
            {String(d.last_feedback.created_at).slice(0, 16)}）
          </p>
        ) : null}
      </div>

      <div className="sheet-foot">
        {ended ? (
          <button type="button" className="btn block ghost" disabled>
            活动已结束
          </button>
        ) : d.in_plan ? (
          <>
            <button type="button" className="btn block primary" onClick={onGoToday}>
              去今日计划
            </button>
            <button type="button" className="btn block text" onClick={() => onRemove(d.id)}>
              移出计划
            </button>
          </>
        ) : (
          <button type="button" className="btn block primary" onClick={() => onAdd(d.id)}>
            加入今日计划
          </button>
        )}
      </div>
    </>
  );
}
