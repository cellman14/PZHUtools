const DAY_MS = 86_400_000;

export function pad2(value: number): string {
  return String(value).padStart(2, '0');
}

export function parseTime(value: string | null | undefined): Date | null {
  if (!value) return null;
  const text = String(value).trim();
  if (!text) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?/.exec(text);
  if (match) {
    if (match[7]) {
      const zone = match[7].length === 1 ? 'Z' : match[7].replace(/^([+-]\d{2}):?(\d{2})$/, '$1:$2');
      const zoned = new Date(
        `${match[1]}-${match[2]}-${match[3]}T${match[4] ?? '00'}:${match[5] ?? '00'}:${match[6] ?? '00'}${zone}`,
      );
      if (!Number.isNaN(zoned.getTime())) return zoned;
    } else {
      return new Date(
        Number(match[1]), Number(match[2]) - 1, Number(match[3]),
        Number(match[4] ?? 0), Number(match[5] ?? 0), Number(match[6] ?? 0),
      );
    }
  }
  const fallback = new Date(text);
  return Number.isNaN(fallback.getTime()) ? null : fallback;
}

export function safeUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value, location.origin);
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : null;
  } catch (error) {
    return null;
  }
}

export function dateKey(date: Date): string {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

export function todayKey(now = new Date()): string {
  return dateKey(now);
}

export function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

export function dayDelta(from: Date, to: Date): number {
  return Math.round((startOfDay(from).getTime() - startOfDay(to).getTime()) / DAY_MS);
}

export function weekdayIndex(date: Date): number {
  return date.getDay() || 7;
}

export function addDays(date: Date, days: number): Date {
  const next = new Date(date);
  next.setDate(next.getDate() + days);
  return next;
}

export function minutesOf(value: string | null | undefined): number {
  const [hour, minute] = String(value ?? '').split(':').map(Number);
  return (hour || 0) * 60 + (minute || 0);
}

export function formatClock(date: Date): string {
  return `${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
}

export type DueBucket = 'overdue' | 'today' | 'week' | 'later' | 'none';

export function dueBucket(value: string | null | undefined, now = new Date()): DueBucket {
  const due = parseTime(value);
  if (!due) return 'none';
  const delta = dayDelta(due, now);
  if (delta < 0) return 'overdue';
  if (delta === 0) return 'today';
  if (delta <= 7 - weekdayIndex(now)) return 'week';
  return 'later';
}

export interface DueLabel {
  text: string;
  tone: 'red' | 'amber' | 'normal';
}

export function formatDue(value: string | null | undefined, now = new Date()): DueLabel {
  const due = parseTime(value);
  if (!due) return { text: value ? String(value) : '无截止时间', tone: 'normal' };
  const delta = dayDelta(due, now);
  const clock = formatClock(due);
  if (delta < 0) return { text: `已逾期 ${-delta} 天`, tone: 'red' };
  if (delta === 0) return { text: `今天 ${clock}`, tone: 'amber' };
  if (delta === 1) return { text: `明天 ${clock}`, tone: 'amber' };
  const year = due.getFullYear() === now.getFullYear() ? '' : `${due.getFullYear()} 年 `;
  return { text: `${year}${due.getMonth() + 1} 月 ${due.getDate()} 日`, tone: 'normal' };
}

export function formatStamp(value: string | null | undefined, now = new Date()): string {
  const stamp = parseTime(value);
  if (!stamp) return value ? String(value) : '';
  const hasClock = /\d{1,2}:\d{2}/.test(String(value));
  const delta = dayDelta(now, stamp);
  const tail = hasClock ? ` ${formatClock(stamp)}` : '';
  if (delta === 0) return `今天${tail}`;
  if (delta === 1) return `昨天${tail}`;
  if (delta === 2) return `前天${tail}`;
  const year = stamp.getFullYear() === now.getFullYear() ? '' : `${stamp.getFullYear()} 年 `;
  return `${year}${stamp.getMonth() + 1} 月 ${stamp.getDate()} 日`;
}

export function formatMoment(value: Date, now = new Date()): string {
  const delta = dayDelta(now, value);
  const clock = formatClock(value);
  if (delta === 0) return `今天 ${clock}`;
  if (delta === 1) return `昨天 ${clock}`;
  if (delta === 2) return `前天 ${clock}`;
  const year = value.getFullYear() === now.getFullYear() ? '' : `${value.getFullYear()} 年 `;
  return `${year}${value.getMonth() + 1} 月 ${value.getDate()} 日 ${clock}`;
}

interface WeekEventLike {
  week: number;
  date?: string;
  day_index?: number;
}

export function currentWeek(
  weeks: number[],
  events: WeekEventLike[],
  week1Monday: string | null | undefined,
  now = new Date(),
): number | null {
  const monday = parseTime(week1Monday ?? undefined);
  if (monday) {
    const week = Math.floor(dayDelta(now, monday) / 7) + 1;
    if (week >= 1) return week;
    return null;
  }
  const dated = events
    .map((event) => ({ event, at: parseTime(event.date ?? null) }))
    .filter((item): item is { event: WeekEventLike; at: Date } => item.at !== null);
  if (dated.length) {
    const exact = dated.find((item) => dayDelta(item.at, now) === 0);
    if (exact) return exact.event.week;
    const upcoming = dated
      .filter((item) => dayDelta(item.at, now) > 0)
      .sort((a, b) => a.at.getTime() - b.at.getTime());
    if (upcoming[0]) return upcoming[0].event.week;
    return dated[dated.length - 1]?.event.week ?? null;
  }
  return weeks[0] ?? null;
}
