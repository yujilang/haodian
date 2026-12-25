import type { ReactNode } from 'react';
import type { ActivityBase, AppInfo, FilterKey, LibraryData, SettingsData } from '../types';
import { deadlineLabel, fmtMoney } from '../lib/format';
import { GridIcon } from './Icons';

interface Props {
  library: LibraryData | null;
  apps: AppInfo[];
  settings: SettingsData | null;
  onOpenDetail: (id: number) => void;
  onAdd: (id: number) => void;
  onOpenSubs: () => void;
  onFilter: (filter: FilterKey) => void;
}

const SEGS: [FilterKey, string][] = [
  ['all', '全部'],
  ['new', '新增'],
  ['ending', '将截止'],
  ['free', '无需消费'],
];

function ActivityCard({
  a,
  onOpenDetail,
  onAdd,
}: {
  a: ActivityBase;
  onOpenDetail: (id: number) => void;
  onAdd: (id: number) => void;
}) {
  const ended = a.status !== 'active';
  const dl = deadlineLabel(a);

  const tags: ReactNode[] = [];
  if (a.requires_spend) tags.push(<span key="spend" className="tag warn">需消费</span>);
  else if (a.category === 'coupon') tags.push(<span key="spend" className="tag warn">券需下单</span>);
  else tags.push(<span key="spend" className="tag ok">无需消费</span>);
  if (a.requires_nfc) tags.push(<span key="nfc" className="tag">需碰一下</span>);
  if (a.requires_signup) tags.push(<span key="signup" className="tag">需入会/授权</span>);
  if (a.requires_invite) tags.push(<span key="invite" className="tag">需分享</span>);
  if (a.region && a.region !== '全国') tags.push(<span key="region" className="tag">{a.region}</span>);

  const rewardLine = `${a.reward_desc}${a.hourly ? ` · ≈ ${fmtMoney(a.hourly)}/时` : ''}`;

  return (
    <article className={`act${ended ? ' ended' : ''}`} onClick={() => onOpenDetail(a.id)}>
      <div className="act-top">
        <span className="app-tag">
          <i className="dot" style={{ background: a.app_color }} />
          {a.app_name}
        </span>
        <span className="cadence">{a.cadence_label}</span>
        {a.is_new && !ended ? <span className="badge new">新</span> : null}
        <span className={`deadline ${dl.cls}`}>{dl.text}</span>
      </div>
      <h3 className="act-title">{a.title}</h3>
      <p className="act-sum">{a.summary}</p>
      <div className="tags">{tags}</div>
      <div className="act-foot">
        <span className="reward">{rewardLine}</span>
        {ended ? (
          <span className="tag">已结束</span>
        ) : a.in_plan ? (
          <span className="btn sm soft">已在计划</span>
        ) : (
          <button
            type="button"
            className="btn sm dark"
            onClick={(e) => {
              e.stopPropagation();
              onAdd(a.id);
            }}
          >
            ＋ 加入计划
          </button>
        )}
      </div>
    </article>
  );
}

export default function LibraryView({ library, apps, settings, onOpenDetail, onAdd, onOpenSubs, onFilter }: Props) {
  const enabled = apps.filter((a) => a.enabled);
  const autoOn = settings?.auto_refresh_enabled ?? true;
  const eyebrow = autoOn ? `每天 ${settings?.auto_refresh_time ?? '06:00'} 自动更新` : '自动更新已关闭';

  return (
    <>
      <header className="page-head">
        <div>
          <div className="eyebrow">{eyebrow}</div>
          <h1>羊毛库</h1>
        </div>
        <button type="button" className="btn sm ghost" onClick={onOpenSubs}>
          订阅 App
        </button>
      </header>

      <div className="subs">
        {enabled.length ? (
          enabled.map((a) => (
            <span key={a.id} className="sub-chip">
              <i className="dot" style={{ background: a.color }} />
              {a.name}
            </span>
          ))
        ) : (
          <span className="sub-chip">还没订阅任何 App，点右上角「订阅 App」</span>
        )}
      </div>

      <div className="seg">
        {SEGS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={library && library.filter === key ? 'on' : ''}
            onClick={() => onFilter(key)}
          >
            {label}
            <span className="n">{library && library.counts ? library.counts[key] : ''}</span>
          </button>
        ))}
      </div>

      {!library ? (
        <div className="loading">加载中…</div>
      ) : library.items.length === 0 ? (
        <div className="empty">
          <div className="empty-ic">
            <GridIcon />
          </div>
          <h2>这里还没有活动</h2>
          <p>
            {enabled.length
              ? autoOn
                ? `换个筛选条件，或者在「订阅 App」里手动更新一次。`
                : '自动更新已关闭，可在「订阅 App」里开启或手动更新。'
              : '先在右上角订阅几个 App，它们的活动才会出现在这里。'}
          </p>
        </div>
      ) : (
        library.items.map((a) => <ActivityCard key={a.id} a={a} onOpenDetail={onOpenDetail} onAdd={onAdd} />)
      )}
    </>
  );
}
