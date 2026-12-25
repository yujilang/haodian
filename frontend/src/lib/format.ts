import type { ActivityBase, DeadlineClass, FeedbackResult } from '../types';

export const FB_LABEL: Record<string, string> = {
  got: '领到了',
  no_entry: '没找到入口',
  ended: '已结束',
  changed: '规则变了',
};

export const FEEDBACK_OPTIONS: { result: FeedbackResult; label: string }[] = [
  { result: 'got', label: '领到了' },
  { result: 'no_entry', label: '没找到入口' },
  { result: 'ended', label: '已结束' },
  { result: 'changed', label: '规则变了' },
];

export function fmtMoney(n: number | null | undefined): string {
  const v = Math.round((Number(n) || 0) * 100) / 100;
  return `¥${v}`;
}

/** '2026-12-25' -> '12月25日' */
export function md(s: string): string {
  const [, m, d] = String(s).split('-').map(Number);
  return `${m}月${d}日`;
}

export function fmtMin(m: number): string {
  if (!m) return '';
  return m < 1 ? '30 秒' : `${Math.round(m)} 分钟`;
}

export function deadlineLabel(a: Pick<ActivityBase, 'status' | 'days_left'>): { text: string; cls: DeadlineClass } {
  if (a.status !== 'active') return { text: '已结束', cls: 'gray' };
  if (a.days_left === 0) return { text: '今天截止', cls: 'red' };
  if (a.days_left === 1) return { text: '明天截止', cls: 'amber' };
  if (a.days_left <= 3) return { text: `还剩 ${a.days_left} 天`, cls: 'amber' };
  return { text: `还剩 ${a.days_left} 天`, cls: 'gray' };
}

export function dayLabel(date: string, todayDate: string, isToday: boolean, isYesterday: boolean): string {
  if (date === todayDate || isToday) return '今天';
  if (isYesterday) return '昨天';
  return md(date);
}
