import type { TodayData, TodayItem } from '../types';
import { fmtMoney } from '../lib/format';
import { CheckIcon, ChevIcon, GridIcon } from './Icons';

interface Props {
  today: TodayData | null;
  loadError: string;
  onOpenDetail: (id: number) => void;
  onCheck: (item: TodayItem) => void;
  onOpenUpdates: () => void;
  onGoLibrary: () => void;
  onOpenSubs: () => void;
}

function HeroCard({ summary }: { summary: TodayData['summary'] }) {
  return (
    <section className="hero">
      <div className="hero-top">
        <span className="hero-label">预计至高</span>
        <span className="hero-pill">已到手 {fmtMoney(summary.earned)}</span>
      </div>
      <div className="hero-num">{fmtMoney(summary.estimate)}</div>
      <div className="bar">
        <i style={{ width: `${summary.progress}%` }} />
      </div>
      <div className="hero-meta">
        {summary.count} 项 · 已完成 {summary.done_count} 项 · 还剩约 {summary.minutes} 分钟
      </div>
    </section>
  );
}

function TaskRow({
  item: it,
  onOpenDetail,
  onCheck,
}: {
  item: TodayItem;
  onOpenDetail: (id: number) => void;
  onCheck: (item: TodayItem) => void;
}) {
  const done = it.state === 'done';
  const isMoney = it.estimate > 0;

  let rightVal: string;
  if (done) rightVal = `+${fmtMoney(it.actual_amount || 0)}`;
  else if (isMoney) rightVal = `+${fmtMoney(it.estimate)}`;
  else if (it.category === 'coupon') rightVal = '券';
  else if (it.category === 'points') rightVal = '积分';
  else if (it.category === 'lottery') rightVal = '抽奖';
  else rightVal = '随机';

  let rightSub = '';
  if (done) rightSub = '已入账';
  else if (it.days_left === 0) rightSub = '今天截止';
  else if (it.days_left === 1) rightSub = '明天截止';
  else if (isMoney) rightSub = '至高';
  else if (it.days_left <= 3) rightSub = `还剩 ${it.days_left} 天`;
  const hot = !done && it.days_left <= 1;

  return (
    <div className={`task${done ? ' done' : ''}`} onClick={() => onOpenDetail(it.id)}>
      <button
        type="button"
        className={`check${done ? ' done' : ''}`}
        aria-label={done ? '已打卡' : '打卡'}
        disabled={done}
        onClick={(e) => {
          e.stopPropagation();
          if (!done) onCheck(it);
        }}
      >
        <CheckIcon />
      </button>
      <div className="task-main">
        <div className="task-title">{it.title}</div>
        <div className="task-meta">
          {it.app_name} · {it.cadence_label}
          {it.requires_spend ? (
            <>
              {' · '}
              <span className="warn">需消费</span>
            </>
          ) : null}
        </div>
      </div>
      <div className="task-amt">
        <div className={`v${isMoney || done ? '' : ' plain'}`}>{rightVal}</div>
        <div className={`s${hot ? ' hot' : ''}`}>{rightSub}</div>
      </div>
    </div>
  );
}

export default function TodayView({
  today,
  loadError,
  onOpenDetail,
  onCheck,
  onOpenUpdates,
  onGoLibrary,
  onOpenSubs,
}: Props) {
  const head = (
    <header className="page-head">
      <div>
        <div className="eyebrow">{today ? `${today.month_day} ${today.weekday_label}` : '正在加载'}</div>
        <h1>今日羊毛</h1>
      </div>
      <button type="button" className="btn sm ghost" onClick={onOpenSubs}>
        订阅与更新
      </button>
    </header>
  );

  if (loadError) {
    return (
      <>
        {head}
        <div className="loading">
          加载失败：{loadError}
          <br />
          请确认本地服务（backend 目录 python run.py）正在运行
        </div>
      </>
    );
  }

  if (!today) {
    return (
      <>
        {head}
        <div className="loading">加载中…</div>
      </>
    );
  }

  const { must, extra, done } = today.items;

  let strip = null;
  const parts: string[] = [];
  if (today.updates.new) parts.push(`新增 ${today.updates.new} 条`);
  if (today.updates.ending) parts.push(`2 天内截止 ${today.updates.ending} 条`);
  if (parts.length) {
    strip = (
      <button type="button" className="strip" onClick={onOpenUpdates}>
        <span className="dot" />
        <span>今日更新：{parts.join(' · ')}</span>
        <span className="chev">
          <ChevIcon />
        </span>
      </button>
    );
  }

  if (today.summary.count === 0) {
    const hint =
      today.updates.new || today.updates.ending
        ? '羊毛库里有新增和快截止的活动，挑几件放进今日计划，之后到点提醒你。'
        : '去羊毛库挑几件想做的活动；加进来的才会进今日计划。';
    return (
      <>
        {head}
        {strip}
        <div className="empty">
          <div className="empty-ic">
            <GridIcon />
          </div>
          <h2>今天还没挑羊毛</h2>
          <p>{hint}</p>
          <button type="button" className="btn primary" onClick={onGoLibrary}>
            去羊毛库挑一挑
          </button>
        </div>
      </>
    );
  }

  return (
    <>
      {head}
      <HeroCard summary={today.summary} />
      {strip}
      {must.length > 0 && (
        <>
          <div className="sec-head">
            <h2>必做 · 时薪最高</h2>
            <span className="hint">{must.length} 项</span>
          </div>
          {must.map((it) => (
            <TaskRow key={it.item_id} item={it} onOpenDetail={onOpenDetail} onCheck={onCheck} />
          ))}
        </>
      )}
      {extra.length > 0 && (
        <>
          <div className="sec-head">
            <h2>顺手做</h2>
          </div>
          {extra.map((it) => (
            <TaskRow key={it.item_id} item={it} onOpenDetail={onOpenDetail} onCheck={onCheck} />
          ))}
        </>
      )}
      {done.length > 0 && (
        <>
          <div className="sec-head">
            <h2>已打卡</h2>
            <span className="hint">已到手 {fmtMoney(today.summary.earned)}</span>
          </div>
          {done.map((it) => (
            <TaskRow key={it.item_id} item={it} onOpenDetail={onOpenDetail} onCheck={onCheck} />
          ))}
        </>
      )}
    </>
  );
}
