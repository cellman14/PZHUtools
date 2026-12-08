<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import type { Course, Schedule, ScheduleEvent } from '../lib/api';
  import { addDays, currentWeek, minutesOf, parseTime, weekdayIndex } from '../lib/format';

  export let schedule: Schedule | null = null;
  export let courses: Course[] = [];
  export let onNotify: (text: string) => void = () => {};

  const DAY_NAMES = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

  let weekIndex = -1;
  let now = new Date();

  $: nowMin = now.getHours() * 60 + now.getMinutes();
  $: events = schedule?.weekly ?? [];
  $: weeks = Array.from(new Set(events.map((event) => event.week))).sort((a, b) => a - b);
  $: if (weeks.length && weekIndex < 0) {
    const hit = currentWeek(weeks, events, schedule?.week1_monday, now);
    weekIndex = Math.max(0, weeks.indexOf(hit ?? weeks[0]));
  }
  $: safeIndex = Math.max(0, Math.min(weekIndex, weeks.length - 1));
  $: week = weeks[safeIndex] ?? null;
  $: weekEvents = events.filter((event) => event.week === week);
  $: slots = Array.from(new Set(weekEvents.map((event) => `${event.period}|${event.time}`)))
    .map((key) => {
      const [period, time] = key.split('|');
      const [start, end] = time.split('-');
      return { key, period, time, start, end };
    })
    .sort((a, b) => minutesOf(a.start) - minutesOf(b.start));
  $: rows = slots.map((slot) => ({
    ...slot,
    cells: DAY_NAMES.map((_, index) => {
      const day = index + 1;
      return weekEvents.find(
        (event) => event.day_index === day && event.time === slot.time && event.period === slot.period,
      ) ?? weekEvents.find((event) => event.day_index === day && event.time === slot.time) ?? null;
    }),
  }));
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

  onMount(() => {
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
          第 {week} 周{safeIndex === weeks.indexOf(currentWeekNo) ? ' · 本周' : ''} · {weekEvents.length} 节课{schedule?.reason ? ` · ${schedule.reason}` : ''}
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
          {#if slots.length === 0}
            <tr><td colspan="8" style="padding:36px;text-align:center;color:var(--ink-3);font-size:13px">{weeks.length ? '这一周没有课程。' : '课表为空。登录教务或学习通后会自动同步。'}</td></tr>
          {:else}
            {#each rows as row (row.key)}
              <tr>
                <th scope="row" class="tt-slot" class:is-now={week === currentWeekNo && nowMin >= minutesOf(row.start) && nowMin < minutesOf(row.end)}>
                  <b>{row.period}</b><span>{row.start}–{row.end}</span>
                </th>
                {#each row.cells as event, index}
                  <td class:is-today={dayIndex === index + 1}>
                    {#if event}
                      <button
                        class={`tt-course c${colorOf(courseName(event))}`}
                        class:is-live={week === currentWeekNo && dayIndex === index + 1 && nowMin >= minutesOf(row.start) && nowMin < minutesOf(row.end)}
                        title={detail(event)}
                        on:click={() => onNotify(detail(event))}
                      >
                        <b>{courseName(event)}</b>
                        {#if teacherName(event)}<span class="tt-room">{teacherName(event)}</span>{/if}
                        <span class="tt-room">{event.room || '地点待定'}</span>
                      </button>
                    {/if}
                  </td>
                {/each}
              </tr>
            {/each}
          {/if}
        </tbody>
      </table>
    </div>
  </div>

  <p class="muted" style="margin-top:12px;padding:0 4px">
    共 {courses.length} 门课程 · 点击课程查看详情。数据来自本机缓存，源不可用时仍可查看。
  </p>
</section>
