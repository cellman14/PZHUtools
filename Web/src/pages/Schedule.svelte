<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import { messageOf, type Course, type Schedule, type ScheduleEvent } from '../lib/api';
  import { addDays, currentWeek, minutesOf, parseTime, todayKey, weekdayIndex } from '../lib/format';

  export let schedule: Schedule | null = null;
  export let courses: Course[] = [];
  export let onNotify: (text: string) => void = () => {};
  export let onRefresh: (force: boolean) => Promise<string> = async () => '';

  const DAY_NAMES = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
  const SECTION_NAMES = ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十', '十一', '十二'];
  const STANDARD_SLOT_TIMES = ['08:00-09:40', '10:10-11:50', '15:00-16:40', '17:00-18:40', '19:40-21:20'];

  function sectionNumber(token: string): number | null {
    const digits: Record<string, number> = { 一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9 };
    if (token.startsWith('十')) return 10 + (digits[token[1]] ?? 0);
    const first = digits[token[0]];
    if (first === undefined) return null;
    if (token.length === 1) return first;
    return first * 10 + (digits[token[1]] ?? 0);
  }

  function sectionsOf(period: string): number[] {
    return Array.from(new Set(
      period
        .replace(/第/g, '')
        .replace(/节/g, '、')
        .split(/[、，,/和\s]+/)
        .filter(Boolean)
        .map(sectionNumber)
        .filter((value): value is number => value !== null && value > 0),
    ));
  }

  function majority(times: Map<string, number> | undefined): string {
    if (!times) return '';
    let best = '';
    let score = -1;
    times.forEach((count, value) => {
      if (count > score || (count === score && value < best)) {
        best = value;
        score = count;
      }
    });
    return best;
  }

  function bump(tally: Map<number, Map<string, number>>, key: number, value: string): void {
    const times = tally.get(key) ?? new Map<string, number>();
    times.set(value, (times.get(value) ?? 0) + 1);
    tally.set(key, times);
  }

  function slotTime(section: number, voted: Map<number, string>): string {
    const direct = voted.get(section);
    if (direct) return direct;
    const starts = new Map<string, number>();
    const ends = new Map<string, number>();
    for (const event of weekEvents) {
      const sections = sectionsOf(event.period);
      if (sections.length < 2 || !event.time) continue;
      const [start = '', end = ''] = event.time.split('-');
      if (start && Math.min(...sections) === section) starts.set(start, (starts.get(start) ?? 0) + 1);
      if (end && Math.max(...sections) === section) ends.set(end, (ends.get(end) ?? 0) + 1);
    }
    const [standardStart = '', standardEnd = ''] = (STANDARD_SLOT_TIMES[section - 1] ?? '').split('-');
    const start = majority(starts) || standardStart;
    const end = majority(ends) || standardEnd;
    return start && end ? `${start}-${end}` : '';
  }

  let weekIndex = -1;
  let now = new Date();
  let refreshing = false;

  $: nowMin = now.getHours() * 60 + now.getMinutes();
  $: events = schedule?.weekly ?? [];
  $: exams = (() => {
    const seen = new Set<string>();
    return events
      .filter((event) => event.type_name === '考务类')
      .filter((event) => {
        const key = `${event.date}|${event.time}|${event.course}`;
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
      })
      .sort((a, b) => `${a.date} ${a.time}`.localeCompare(`${b.date} ${b.time}`));
  })();
  $: courseEvents = events.filter((event) => event.type_name !== '考务类');
  $: weeks = Array.from(new Set(events.map((event) => event.week))).sort((a, b) => a - b);
  $: if (weeks.length && weekIndex < 0) {
    const hit = currentWeek(weeks, events, schedule?.week1_monday, now);
    weekIndex = Math.max(0, weeks.indexOf(hit ?? weeks[0]));
  }
  $: safeIndex = Math.max(0, Math.min(weekIndex, weeks.length - 1));
  $: week = weeks[safeIndex] ?? null;
  $: weekEvents = courseEvents.filter((event) => event.week === week);
  $: weekExams = exams.filter((event) => event.week === week);
  $: sectionTimes = (() => {
    const tally = new Map<number, Map<string, number>>();
    for (const event of weekEvents) {
      const sections = sectionsOf(event.period);
      if (sections.length !== 1 || !event.time) continue;
      bump(tally, sections[0], event.time);
    }
    const canonical = new Map<number, string>();
    tally.forEach((times, section) => {
      const best = majority(times);
      if (best) canonical.set(section, best);
    });
    return canonical;
  })();
  $: sectionRows = Array.from(new Set(weekEvents.flatMap((event) => sectionsOf(event.period))))
    .sort((a, b) => a - b)
    .map((section) => {
      const time = slotTime(section, sectionTimes);
      const [start = '', end = ''] = time.split('-');
      return { key: `s${section}`, section, period: `第${SECTION_NAMES[section - 1] ?? section}节`, time, start, end };
    });
  $: strayRows = (() => {
    const stray = weekEvents.filter((event) => sectionsOf(event.period).length === 0);
    return Array.from(new Set(stray.map((event) => `${event.period}|${event.time}`)))
      .map((key) => {
        const [period, time] = key.split('|');
        const [start = '', end = ''] = time.split('-');
        return {
          key: `x${key}`,
          period,
          time,
          start,
          end,
          cells: DAY_NAMES.map((_, index) => {
            const hit = stray.find(
              (event) => event.day_index === index + 1 && event.period === period && event.time === time,
            );
            return hit ? { event: hit, span: 1 } : null;
          }),
        };
      })
      .sort((a, b) => minutesOf(a.start) - minutesOf(b.start));
  })();
  $: rows = (() => {
    const rowSections = sectionRows.map((row) => row.section);
    const owners = DAY_NAMES.map(() => new Map<number, ScheduleEvent>());
    for (const event of weekEvents) {
      const sections = sectionsOf(event.period);
      if (sections.length === 0) continue;
      const rowIndex = rowSections.indexOf(Math.min(...sections));
      const ownerMap = owners[(event.day_index ?? 0) - 1];
      if (!ownerMap || rowIndex < 0 || ownerMap.has(rowIndex)) continue;
      ownerMap.set(rowIndex, event);
    }
    const dayCells = owners.map((ownerMap) => {
      const placed = new Map<number, { event: ScheduleEvent; span: number }>();
      const covered = new Set<number>();
      for (const [rowIndex, event] of Array.from(ownerMap.entries()).sort((a, b) => a[0] - b[0])) {
        const sections = sectionsOf(event.period);
        let span = 1;
        while (
          rowIndex + span < rowSections.length
          && sections.includes(rowSections[rowIndex + span])
          && !ownerMap.has(rowIndex + span)
        ) span += 1;
        placed.set(rowIndex, { event, span });
        for (let index = rowIndex + 1; index < rowIndex + span; index += 1) covered.add(index);
      }
      return { placed, covered };
    });
    return [
      ...sectionRows.map((slot, rowIndex) => ({
        ...slot,
        cells: dayCells.map(({ placed, covered }) => placed.get(rowIndex) ?? (covered.has(rowIndex) ? { covered: true } : null)),
      })),
      ...strayRows,
    ];
  })();
  $: headerDates = DAY_NAMES.map((_, index) => {
    const hit = weekEvents.find((event) => event.day_index === index + 1 && event.date);
    if (hit?.date) return parseTime(hit.date)?.getDate() ?? '';
    const monday = parseTime(schedule?.week1_monday ?? null);
    if (!monday || week === null) return '';
    return addDays(monday, (week - 1) * 7 + index).getDate();
  });
  $: dayIndex = weekdayIndex(now);
  $: currentWeekNo = currentWeek(weeks, events, schedule?.week1_monday, now);
  $: title = schedule?.semester ?? '本学期';

  function colorOf(name: string): number {
    let hash = 0;
    for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
    return (hash % 5) + 1;
  }

  function courseName(event: ScheduleEvent): string {
    return event.course.split(' · ')[0] || event.course;
  }

  function teacherName(event: ScheduleEvent): string {
    return event.course.split(' · ')[1] ?? '';
  }

  function detail(event: ScheduleEvent): string {
    return [courseName(event), teacherName(event), event.room, `${event.time} · ${event.period}`]
      .filter(Boolean).join(' · ');
  }

  function examDay(event: ScheduleEvent): string {
    const date = parseTime(event.date);
    return date ? `${date.getMonth() + 1}月${date.getDate()}日` : event.date;
  }

  function examWeekday(event: ScheduleEvent): string {
    const date = parseTime(event.date);
    return date ? DAY_NAMES[weekdayIndex(date) - 1] ?? '' : '';
  }

  async function refresh(force = true): Promise<void> {
    if (refreshing) return;
    refreshing = true;
    try {
      const text = await onRefresh(force);
      if (force && text) onNotify(text);
    } catch (err) {
      if (force) onNotify(`刷新失败：${messageOf(err)}`);
    } finally {
      refreshing = false;
    }
  }

  onMount(() => {
    void refresh(false);
    const timer = window.setInterval(() => { now = new Date(); }, 60_000);
    return () => window.clearInterval(timer);
  });
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">{title}</p>
      <h1>课表</h1>
      <p class="sub">
        {#if week}
          第 {week} 周{safeIndex === weeks.indexOf(currentWeekNo) ? ' · 本周' : ''} · {weekEvents.length} 节课{weekExams.length ? ` · ${weekExams.length} 场考试` : ''}{schedule?.reason ? ` · ${schedule.reason}` : ''}
        {:else}
          暂无课表数据{schedule?.reason ? ` · ${schedule.reason}` : ''}
        {/if}
      </p>
    </div>
    <div class="head-actions">
      {#if weeks.length}
        <div class="weeknav">
          <button class="icon-btn sm" aria-label="上一周" disabled={safeIndex <= 0} on:click={() => (weekIndex = Math.max(0, safeIndex - 1))}><Icon name="chevron-l" small /></button>
          <strong>第 {week} 周</strong>
          <button class="icon-btn sm" aria-label="下一周" disabled={safeIndex >= weeks.length - 1} on:click={() => (weekIndex = Math.min(weeks.length - 1, safeIndex + 1))}><Icon name="chevron-r" small /></button>
        </div>
      {/if}
      <button class="btn" disabled={refreshing} on:click={() => refresh(true)}><Icon name="refresh" />{refreshing ? '刷新中' : '刷新'}</button>
      <button class="btn" on:click={() => onNotify('导出日历功能后续开放')}><Icon name="external" />导出</button>
    </div>
  </div>

  <div class="card schedule-card">
    <div class="tt-scroll">
      <table class="timetable" aria-label="周课表">
        <caption class="sr-only">行是节次，列是星期，课程单元格内是课程名与教室</caption>
        <colgroup><col style="width:98px" /><col span="7" /></colgroup>
        <thead>
          <tr>
            <th class="tt-corner" scope="col">节次</th>
            {#each DAY_NAMES as name, index}
              <th scope="col" class:is-today={dayIndex === index + 1}><span>{name}</span><b>{headerDates[index]}</b></th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#if rows.length === 0}
            <tr><td colspan="8" style="padding:36px;text-align:center;color:var(--ink-3);font-size:13px">{weeks.length ? '这一周没有课程。' : '课表为空。登录教务或学习通后会自动同步。'}</td></tr>
          {:else}
            {#each rows as row (row.key)}
              <tr>
                <th scope="row" class="tt-slot" class:is-now={week === currentWeekNo && nowMin >= minutesOf(row.start) && nowMin < minutesOf(row.end)}>
                  <b>{row.period}</b>{#if row.time}<span>{row.start}–{row.end}</span>{/if}
                </th>
                {#each row.cells as cell, index}
                  {#if !cell?.covered}
                    <td class:is-today={dayIndex === index + 1} rowspan={cell?.span > 1 ? cell.span : undefined}>
                      {#if cell?.event}
                        {@const event = cell.event}
                        {@const eventStart = event.time.split('-')[0] ?? ''}
                        {@const eventEnd = event.time.split('-')[1] ?? ''}
                        <button
                          class={`tt-course c${colorOf(courseName(event))}`}
                          class:is-live={week === currentWeekNo && dayIndex === index + 1 && nowMin >= minutesOf(eventStart) && nowMin < minutesOf(eventEnd)}
                          title={detail(event)}
                          on:click={() => onNotify(detail(event))}
                        >
                          <b>{courseName(event)}</b>
                          {#if teacherName(event)}<span class="tt-room">{teacherName(event)}</span>{/if}
                          <span class="tt-room">{event.room || '地点待定'}</span>
                        </button>
                      {/if}
                    </td>
                  {/if}
                {/each}
              </tr>
            {/each}
          {/if}
        </tbody>
      </table>
    </div>
  </div>

  {#if exams.length}
    <section class="card exam-card" aria-label="考试安排">
      <header class="card-head">
        <div class="card-title"><h2>考试安排</h2><span class="count">{exams.length}</span></div>
        <span class="muted">考务类，不计入课表</span>
      </header>
      <ul class="exam-list">
        {#each exams as exam (exam.date + exam.time + exam.course)}
          <li class="exam-row" class:is-past={exam.date < todayKey(now)}>
            <div class="exam-when">
              <b>{examDay(exam)}</b>
              <span>{examWeekday(exam)} · 第 {exam.week} 周</span>
            </div>
            <div class="exam-what">
              <b>{courseName(exam)}</b>
              <span>{exam.room || '地点待定'}</span>
            </div>
            <div class="exam-clock">{exam.time}</div>
          </li>
        {/each}
      </ul>
    </section>
  {/if}

  <p class="muted" style="margin-top:12px;padding:0 4px">
    共 {courses.length} 门课程 · 点击课程查看详情。数据来自本机缓存，源不可用时仍可查看。
  </p>
</section>
