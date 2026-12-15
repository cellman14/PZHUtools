<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import {
    api, messageOf,
    type StudyDetail, type StudyOverview, type StudySignRecord, type StudySummary,
  } from '../lib/api';
  import { demoStudyDetail, demoStudyOverview } from '../lib/demo';
  import { formatMoment, formatStamp, parseTime, weekdayIndex } from '../lib/format';

  export let demo = false;
  export let onNotify: (text: string) => void = () => {};

  type StudyFilter = 'active' | 'completed' | 'ended' | 'all';

  let overview: StudyOverview | null = null;
  let detail: StudyDetail | null = null;
  let selected = '';
  let selectedSummary: StudySummary | null = null;
  let loadingDetail = false;
  let detailError = '';
  let detailRequest = 0;
  let refreshing = false;
  let showAllTasks = false;
  let filter: StudyFilter = 'active';

  const WEEK = ['一', '二', '三', '四', '五', '六', '日'];
  const PERIODS: Array<{ key: string; test: (hour: number) => boolean }> = [
    { key: '凌晨', test: (h) => h < 6 },
    { key: '上午', test: (h) => h >= 6 && h < 12 },
    { key: '下午', test: (h) => h >= 12 && h < 18 },
    { key: '晚上', test: (h) => h >= 18 },
  ];

  interface TeacherHabit {
    teacher: string;
    total: number;
    weekdays: Array<[string, number]>;
    periods: Array<[string, number]>;
    types: Array<[string, number]>;
    last: Date | null;
    averageGapDays: number | null;
    topLabel: string;
    maxWeekday: number;
  }

  onMount(() => {
    if (demo) overview = demoStudyOverview;
    else void loadOverview();
  });

  async function loadOverview(): Promise<void> {
    try {
      overview = await api.studyOverview();
      if (selected && !overview.items.some((item) => item.course_id === selected)) {
        closeDetail();
      }
    } catch (err) {
      onNotify(`读取学习统计失败：${messageOf(err)}`);
    }
  }

  async function refreshAll(): Promise<void> {
    if (demo) {
      onNotify('演示数据不需要更新');
      return;
    }
    refreshing = true;
    try {
      const result = await api.studyRefresh();
      onNotify(result.started
        ? '已开始在后台更新；若学习通要求验证码，会保留旧快照，可稍后重试'
        : '后台任务未装配，可打开课程详情实时更新');
      window.setTimeout(() => void loadOverview(), 2500);
    } catch (err) {
      onNotify(`触发更新失败：${messageOf(err)}`);
    } finally {
      refreshing = false;
    }
  }

  async function openCourse(item: StudySummary): Promise<void> {
    const request = ++detailRequest;
    selected = item.course_id;
    selectedSummary = item;
    detail = null;
    detailError = '';
    showAllTasks = false;
    loadingDetail = true;
    try {
      const loaded = demo ? demoStudyDetail : await api.studyDetail(item.course_id);
      if (request !== detailRequest) return;
      detail = loaded;
      selectedSummary = loaded.summary;
    } catch (err) {
      if (request !== detailRequest) return;
      detailError = messageOf(err);
      onNotify(`读取课程统计失败：${detailError}`);
    } finally {
      if (request === detailRequest) loadingDetail = false;
    }
  }

  function retryDetail(): void {
    if (selectedSummary) void openCourse(selectedSummary);
  }

  function closeDetail(): void {
    detailRequest += 1;
    selected = '';
    selectedSummary = null;
    detail = null;
    detailError = '';
    loadingDetail = false;
  }

  function countBy(records: StudySignRecord[], pick: (row: StudySignRecord) => string) {
    const map = new Map<string, number>();
    for (const row of records) {
      const key = pick(row);
      map.set(key, (map.get(key) ?? 0) + 1);
    }
    return [...map.entries()].sort((a, b) => b[1] - a[1]);
  }

  function hourOf(row: StudySignRecord): number | null {
    return parseTime(row.started_at)?.getHours() ?? null;
  }

  function isEnded(item: StudySummary): boolean {
    return item.ended === true;
  }

  /**
   * 已完成：有任务点的课程看任务点是否全部完成；没有任务点的课程，
   * 看签到与作业是否都已全部完成（至少有一项活动）。
   */
  function isCompleted(item: StudySummary): boolean {
    if (isEnded(item)) return false;
    if (item.task_total > 0) return item.task_done >= item.task_total;
    if (item.sign_total + item.work_total === 0) return false;
    return (item.sign_total === 0 || item.sign_attended >= item.sign_total)
      && (item.work_total === 0 || item.work_done >= item.work_total);
  }

  function teacherHabits(records: StudySignRecord[]): TeacherHabit[] {
    const groups = new Map<string, StudySignRecord[]>();
    for (const row of records) {
      const key = (row.teacher || '').trim() || '未记录';
      const list = groups.get(key);
      if (list) list.push(row);
      else groups.set(key, [row]);
    }
    return [...groups.entries()].map(([teacher, rows]) => {
      const dates = rows
        .map((row) => parseTime(row.started_at))
        .filter((at): at is Date => at !== null)
        .sort((a, b) => a.getTime() - b.getTime());
      const weekdays = WEEK.map((name, index) => [name, rows.filter((row) => {
        const at = parseTime(row.started_at);
        return at !== null && weekdayIndex(at) - 1 === index;
      }).length] as [string, number]);
      const periods = PERIODS.map((period) => [period.key, rows.filter((row) => {
        const hour = hourOf(row);
        return hour !== null && period.test(hour);
      }).length] as [string, number]);
      const types = countBy(rows, (row) => row.sign_type || '签到');
      const gaps = dates.slice(1).map((at, index) => (at.getTime() - dates[index].getTime()) / 86_400_000);
      const averageGapDays = gaps.length
        ? gaps.reduce((sum, value) => sum + value, 0) / gaps.length
        : null;
      const topWeekday = weekdays.reduce((best, row) => (row[1] > best[1] ? row : best), weekdays[0]);
      const topPeriod = periods.reduce((best, row) => (row[1] > best[1] ? row : best), periods[0]);
      return {
        teacher,
        total: rows.length,
        weekdays,
        periods,
        types,
        last: dates[dates.length - 1] ?? null,
        averageGapDays,
        topLabel: topWeekday[1] > 0 && topPeriod[1] > 0
          ? `周${topWeekday[0]}${topPeriod[0]}`
          : '时间未记录',
        maxWeekday: Math.max(1, ...weekdays.map((row) => row[1])),
      };
    }).sort((a, b) => b.total - a.total);
  }

  $: endedItems = overview ? overview.items.filter(isEnded) : [];
  $: completedItems = overview ? overview.items.filter(isCompleted) : [];
  $: activeItems = overview
    ? overview.items.filter((item) => !isEnded(item) && !isCompleted(item))
    : [];
  $: visibleItems = filter === 'active'
    ? activeItems
    : filter === 'completed'
      ? completedItems
      : filter === 'ended'
        ? endedItems
        : (overview?.items ?? []);
  $: habits = detail ? teacherHabits(detail.sign_records) : [];
  $: summary = detail?.summary ?? selectedSummary;
  $: courseUrl = selectedSummary
    ? `https://mooc1.chaoxing.com/mycourse/studentcourse?courseId=${encodeURIComponent(selectedSummary.course_id)}&clazzid=${encodeURIComponent(selectedSummary.class_id)}`
    : '';
  $: visibleTasks = detail
    ? (showAllTasks ? detail.task_points : detail.task_points.slice(0, 20))
    : [];
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">学习通 · 只读统计</p>
      <h1>学习统计</h1>
      <p class="sub">
        {activeItems.length} 门进行中 · 共 {overview?.items.length ?? 0} 门
        {overview?.scanned_at ? ` · 快照 ${formatStamp(overview.scanned_at)}` : ' · 尚无快照'}
        · 官方数据次日更新
      </p>
    </div>
    <div class="head-actions">
      <button class="btn" disabled={refreshing} on:click={refreshAll}>
        <Icon name="refresh" small />{refreshing ? '已触发' : '更新全部'}
      </button>
    </div>
  </div>

  {#if !overview || overview.items.length === 0}
    <div class="card empty">
      还没有学习统计快照。后台每天自动扫一次；也可以点「更新全部」立即触发，或打开某门课程实时拉取。
    </div>
  {:else}
    <div class="filters">
      <button class="btn sm ghost" class:active={filter === 'active'} aria-pressed={filter === 'active'} on:click={() => (filter = 'active')}>
        进行中 {activeItems.length}
      </button>
      <button class="btn sm ghost" class:active={filter === 'completed'} aria-pressed={filter === 'completed'} on:click={() => (filter = 'completed')}>
        已完成 {completedItems.length}
      </button>
      <button class="btn sm ghost" class:active={filter === 'ended'} aria-pressed={filter === 'ended'} on:click={() => (filter = 'ended')}>
        已结课 {endedItems.length}
      </button>
      <button class="btn sm ghost" class:active={filter === 'all'} aria-pressed={filter === 'all'} on:click={() => (filter = 'all')}>
        全部 {overview.items.length}
      </button>
    </div>
    <p class="muted filter-note">已完成：任务点全部完成；没有任务点的课程按签到与作业全部完成判断。</p>

    {#if visibleItems.length === 0}
      <div class="card empty">
        当前筛选下没有课程。已完成和已结课的课程默认收起，可切换上方筛选查看。
      </div>
    {:else}
      <div class="course-grid">
        {#each visibleItems as item (item.course_id)}
          <button class="card course" class:active={selected === item.course_id} on:click={() => openCourse(item)}>
            <div class="course-head">
              <strong class="course-name">{item.name}</strong>
              {#if item.ended}<span class="chip quiet">已结课</span>{/if}
              {#if isCompleted(item)}<span class="chip quiet">已完成</span>{/if}
            </div>
            <div class="line"><span>任务点</span><span>{item.task_done}/{item.task_total} · {item.task_percent}%</span></div>
            <div class="bar"><i style={`width:${Math.min(100, Math.max(0, item.task_percent))}%`}></i></div>
            <div class="line"><span>签到</span><span>{item.sign_attended}/{item.sign_total} · {item.sign_percent}%</span></div>
            <div class="bar"><i style={`width:${Math.min(100, Math.max(0, item.sign_percent))}%`}></i></div>
            <div class="line">
              <span>作业</span>
              <span>{item.work_done}/{item.work_total}{item.work_total > 0 && item.work_score !== null ? ` · ${item.work_score} 分` : ''}</span>
            </div>
            {#if item.task_rank !== null && item.task_total > 0}
              <span class="chip quiet">任务点班级排名 {item.task_rank}/{item.class_size ?? '?'}</span>
            {/if}
          </button>
        {/each}
      </div>
    {/if}
  {/if}

  {#if selected}
    <div class="card detail">
      <div class="card-head">
        <div class="card-title"><h2>{summary?.name ?? '课程统计'}</h2></div>
        <button class="btn ghost sm" on:click={closeDetail}><Icon name="x" small />关闭</button>
      </div>

      {#if loadingDetail}
        <p class="loading">正在实时拉取任务点与签到明细…</p>
      {:else if detailError}
        <div class="detail-error">
          <p><strong>实时明细暂不可用</strong></p>
          <p class="muted">{detailError}</p>
          <p class="muted">下方仍显示每日快照里的摘要。学习通要求验证码时，可在设置里刷新学习通登录态，或稍后再试。</p>
          <div class="error-actions">
            <button class="btn sm" on:click={retryDetail}><Icon name="refresh" small />重试</button>
            <a class="btn sm" href="#settings">刷新登录</a>
            {#if courseUrl}
              <a class="btn sm" href={courseUrl} target="_blank" rel="noreferrer">打开学习通</a>
            {/if}
          </div>
        </div>
      {/if}

      {#if detail?.warnings.length}
        <div class="detail-warning">
          {#each detail.warnings as warning}
            <p>{warning}</p>
          {/each}
        </div>
      {/if}

      {#if summary}
        <div class="stats">
          <div><small>任务点</small><strong>{summary.task_done}/{summary.task_total}</strong></div>
          <div><small>签到出勤</small><strong>{summary.sign_percent}%</strong></div>
          <div><small>作业完成</small><strong>{summary.work_done}/{summary.work_total}</strong></div>
          <div><small>作业得分</small><strong>{summary.work_total > 0 && summary.work_score !== null ? summary.work_score : '—'}</strong></div>
        </div>
      {/if}

      {#if detail}
        <div class="section">
          <h3>任课老师签到习惯</h3>
          {#if detail.sign_records.length === 0}
            <p class="muted">这门课还没有签到记录。</p>
          {:else}
            <p class="muted">
              共 {habits.length} 位老师发起 {detail.sign_records.length} 次签到；按发起人分组统计星期、时段与签到类型。
            </p>
            <div class="teacher-grid">
              {#each habits as habit (habit.teacher)}
                <div class="teacher-card">
                  <div class="teacher-head">
                    <strong>{habit.teacher}</strong>
                    <span class="chip quiet">{habit.total} 次</span>
                  </div>
                  <p class="muted">
                    最常 {habit.topLabel} 发起
                    {#if habit.averageGapDays !== null} · 平均每 {habit.averageGapDays.toFixed(1)} 天一次{/if}
                    {#if habit.last} · 最近 {formatMoment(habit.last)}{/if}
                  </p>
                  <div class="bars">
                    {#each habit.weekdays as row}
                      <div class="bar-row">
                        <span class="bar-label">周{row[0]}</span>
                        <span class="bar-track"><i style={`width:${(row[1] / habit.maxWeekday) * 100}%`}></i></span>
                        <span class="bar-value">{row[1]}</span>
                      </div>
                    {/each}
                  </div>
                  <div class="chips">
                    {#each habit.periods as row}
                      <span class="chip quiet">{row[0]} {row[1]} 次</span>
                    {/each}
                  </div>
                  <div class="chips">
                    {#each habit.types as row}
                      <span class="chip violet">{row[0]} × {row[1]}</span>
                    {/each}
                  </div>
                </div>
              {/each}
            </div>
            <ul class="sign-list">
              {#each detail.sign_records.slice(-8).reverse() as row (row.active_id)}
                <li>
                  <span>{formatStamp(row.started_at)}</span>
                  <span class="muted">{row.teacher || '未记录'} · {row.name || row.sign_type}</span>
                  <span class="chip" class:red={row.status === '缺勤'} class:amber={row.status === '代签'}>{row.status}</span>
                </li>
              {/each}
            </ul>
          {/if}
        </div>

        <div class="section">
          <h3>任务点明细</h3>
          {#if detail.task_points.length === 0}
            <p class="muted">
              {detail.warnings.length
                ? '任务点明细暂不可用，可刷新登录态后重试。'
                : '官方统计没有返回任务点明细。'}
            </p>
          {:else}
            <ul class="task-list">
              {#each visibleTasks as row, index (row.chapter + row.name + index)}
                <li>
                  <span class="task-name">{row.label} {row.name}</span>
                  <span class="muted">{row.kind} · {row.duration}{row.watched ? ` · 已看 ${row.watched}` : ''}</span>
                  <span class="chip" class:blue={row.status === '已完成'}>{row.status}</span>
                </li>
              {/each}
            </ul>
            {#if detail.task_points.length > 20}
              <button class="btn sm" on:click={() => (showAllTasks = !showAllTasks)}>
                {showAllTasks ? '收起' : `展开全部 ${detail.task_points.length} 项`}
              </button>
            {/if}
          {/if}
        </div>
      {/if}
    </div>
  {/if}
</section>

<style>
  .course-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 12px; }
  .course { width: 100%; text-align: left; padding: 15px 16px; display: flex; flex-direction: column; gap: 7px; cursor: pointer; }
  .course:hover { border-color: var(--line-2); }
  .course.active { outline: 2px solid var(--brand); }
  .course-head { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .course-head .course-name { flex: 1 1 auto; font-size: 14px; margin-bottom: 3px; }
  .line { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ink-3); }
  .bar { height: 4px; border-radius: 4px; background: var(--surface-2); overflow: hidden; }
  .bar i { display: block; height: 100%; background: var(--brand); }
  .empty { padding: 30px 18px; text-align: center; color: var(--ink-3); font-size: 13px; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 6px; }
  .filters .btn.active { border-color: var(--brand); color: var(--brand-ink); background: var(--brand-soft); }
  .filter-note { margin: 0 0 14px; font-size: 11px; }
  .detail { margin-top: 18px; padding-bottom: 18px; }
  .loading { padding: 24px 18px; color: var(--ink-3); font-size: 13px; }
  .detail-error { margin: 4px 18px 14px; padding: 12px 14px; border: 1px solid var(--line-2); border-radius: 10px; background: var(--amber-soft); }
  .detail-error p { margin: 0 0 6px; font-size: 12px; }
  .detail-warning { margin: 4px 18px 14px; padding: 10px 14px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface-2); }
  .detail-warning p { margin: 0 0 4px; font-size: 12px; color: var(--ink-2); }
  .error-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
  .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 10px; padding: 4px 18px 14px; }
  .stats div { background: var(--surface-2); border-radius: 8px; padding: 10px 12px; display: flex; flex-direction: column; gap: 4px; }
  .stats small { color: var(--ink-3); font-size: 11px; }
  .stats strong { font-size: 18px; font-weight: 600; }
  .section { padding: 14px 18px 0; border-top: 1px solid var(--line); margin-top: 6px; }
  .section h3 { font-size: 13px; font-weight: 600; margin: 0 0 8px; }
  .bars { display: flex; flex-direction: column; gap: 5px; max-width: 360px; margin: 10px 0; }
  .bar-row { display: flex; align-items: center; gap: 8px; font-size: 12px; }
  .bar-label { width: 30px; color: var(--ink-3); }
  .bar-track { flex: 1; height: 6px; border-radius: 4px; background: var(--surface-2); overflow: hidden; }
  .bar-track i { display: block; height: 100%; background: var(--brand); }
  .bar-value { width: 22px; text-align: right; color: var(--ink-3); }
  .chips { margin: 8px 0; }
  .teacher-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; margin: 10px 0 14px; }
  .teacher-card { border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; background: var(--surface-2); }
  .teacher-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .teacher-head strong { font-size: 13px; }
  .teacher-card .bars { margin: 8px 0; max-width: none; }
  .sign-list, .task-list { list-style: none; margin: 8px 0; padding: 0; }
  .sign-list li, .task-list li { display: flex; align-items: center; gap: 10px; padding: 7px 0; border-bottom: 1px solid var(--line); font-size: 12px; }
  .sign-list li span:first-child { min-width: 130px; }
  .task-list li .task-name { flex: 1; }
</style>
