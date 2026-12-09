<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import {
    api, messageOf,
    type StudyDetail, type StudyOverview, type StudySignRecord, type StudySummary,
  } from '../lib/api';
  import { demoStudyDetail, demoStudyOverview } from '../lib/demo';
  import { formatStamp, parseTime, weekdayIndex } from '../lib/format';

  export let demo = false;
  export let onNotify: (text: string) => void = () => {};

  let overview: StudyOverview | null = null;
  let detail: StudyDetail | null = null;
  let selected = '';
  let loadingDetail = false;
  let refreshing = false;
  let showAllTasks = false;

  const WEEK = ['一', '二', '三', '四', '五', '六', '日'];
  const PERIODS: Array<{ key: string; test: (hour: number) => boolean }> = [
    { key: '凌晨', test: (h) => h < 6 },
    { key: '上午', test: (h) => h >= 6 && h < 12 },
    { key: '下午', test: (h) => h >= 12 && h < 18 },
    { key: '晚上', test: (h) => h >= 18 },
  ];

  onMount(() => {
    if (demo) overview = demoStudyOverview;
    else void loadOverview();
  });

  async function loadOverview(): Promise<void> {
    try {
      overview = await api.studyOverview();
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
        ? '已开始在后台更新，稍后再刷新页面'
        : '后台任务未装配，可打开课程详情实时更新');
      window.setTimeout(() => void loadOverview(), 2500);
    } catch (err) {
      onNotify(`触发更新失败：${messageOf(err)}`);
    } finally {
      refreshing = false;
    }
  }

  async function openCourse(item: StudySummary): Promise<void> {
    selected = item.course_id;
    detail = null;
    showAllTasks = false;
    loadingDetail = true;
    try {
      detail = demo ? demoStudyDetail : await api.studyDetail(item.course_id);
    } catch (err) {
      onNotify(`读取课程统计失败：${messageOf(err)}`);
    } finally {
      loadingDetail = false;
    }
  }

  function closeDetail(): void {
    selected = '';
    detail = null;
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

  $: weekdays = detail
    ? WEEK.map((name, index) => [name, detail!.sign_records.filter((row) => {
        const at = parseTime(row.started_at);
        return at !== null && weekdayIndex(at) - 1 === index;
      }).length] as [string, number])
    : [];
  $: periods = detail
    ? PERIODS.map((period) => [period.key, detail!.sign_records.filter((row) => {
        const hour = hourOf(row);
        return hour !== null && period.test(hour);
      }).length] as [string, number])
    : [];
  $: signTypes = detail ? countBy(detail.sign_records, (row) => row.name) : [];
  $: teachers = detail ? countBy(detail.sign_records, (row) => row.teacher) : [];
  $: visibleTasks = detail
    ? (showAllTasks ? detail.task_points : detail.task_points.slice(0, 20))
    : [];
  $: maxWeekday = Math.max(1, ...weekdays.map((row) => row[1]));
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">学习通 · 只读统计</p>
      <h1>学习统计</h1>
      <p class="sub">
        {overview?.items.length ?? 0} 门课程 ·
        {overview?.scanned_at ? `快照 ${formatStamp(overview.scanned_at)}` : '尚无快照'}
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
    <div class="course-grid">
      {#each overview.items as item (item.course_id)}
        <button class="card course" class:active={selected === item.course_id} on:click={() => openCourse(item)}>
          <strong class="course-name">{item.name}</strong>
          <div class="line"><span>任务点</span><span>{item.task_done}/{item.task_total} · {item.task_percent}%</span></div>
          <div class="bar"><i style={`width:${Math.min(100, Math.max(0, item.task_percent))}%`}></i></div>
          <div class="line"><span>签到</span><span>{item.sign_attended}/{item.sign_total} · {item.sign_percent}%</span></div>
          <div class="bar"><i style={`width:${Math.min(100, Math.max(0, item.sign_percent))}%`}></i></div>
          <div class="line"><span>作业</span><span>{item.work_done}/{item.work_total}{item.work_score !== null ? ` · ${item.work_score} 分` : ''}</span></div>
          {#if item.task_rank !== null}
            <span class="chip quiet">任务点班级排名 {item.task_rank}/{item.class_size ?? '?'}</span>
          {/if}
        </button>
      {/each}
    </div>
  {/if}

  {#if selected}
    <div class="card detail">
      <div class="card-head">
        <div class="card-title"><h2>{detail?.summary.name ?? '课程统计'}</h2></div>
        <button class="btn ghost sm" on:click={closeDetail}><Icon name="x" small />关闭</button>
      </div>

      {#if loadingDetail}
        <p class="loading">正在实时拉取任务点与签到明细…</p>
      {:else if detail}
        <div class="stats">
          <div><small>任务点</small><strong>{detail.summary.task_done}/{detail.summary.task_total}</strong></div>
          <div><small>签到出勤</small><strong>{detail.summary.sign_percent}%</strong></div>
          <div><small>作业完成</small><strong>{detail.summary.work_done}/{detail.summary.work_total}</strong></div>
          <div><small>作业得分</small><strong>{detail.summary.work_score ?? '—'}</strong></div>
        </div>

        <div class="section">
          <h3>老师签到规律</h3>
          {#if detail.sign_records.length === 0}
            <p class="muted">这门课还没有签到记录。</p>
          {:else}
            <p class="muted">
              发起教师：{teachers.map((row) => row[0]).filter(Boolean).join('、') || '未记录'}
              · 共 {detail.sign_records.length} 次
            </p>
            <div class="bars">
              {#each weekdays as row, index}
                <div class="bar-row">
                  <span class="bar-label">周{row[0]}</span>
                  <span class="bar-track"><i style={`width:${(row[1] / maxWeekday) * 100}%`}></i></span>
                  <span class="bar-value">{row[1]}</span>
                </div>
              {/each}
            </div>
            <div class="chips">
              {#each periods as row}
                <span class="chip quiet">{row[0]} {row[1]} 次</span>
              {/each}
            </div>
            <div class="chips">
              {#each signTypes as row}
                <span class="chip violet">{row[0]} × {row[1]}</span>
              {/each}
            </div>
            <ul class="sign-list">
              {#each detail.sign_records.slice(-8).reverse() as row (row.active_id)}
                <li>
                  <span>{formatStamp(row.started_at)}</span>
                  <span class="muted">{row.name}</span>
                  <span class="chip" class:red={row.status === '缺勤'} class:amber={row.status === '代签'}>{row.status}</span>
                </li>
              {/each}
            </ul>
          {/if}
        </div>

        <div class="section">
          <h3>任务点明细</h3>
          {#if detail.task_points.length === 0}
            <p class="muted">官方统计没有返回任务点明细。</p>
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
  .course-name { font-size: 14px; margin-bottom: 3px; }
  .line { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--ink-3); }
  .bar { height: 4px; border-radius: 4px; background: var(--surface-2); overflow: hidden; }
  .bar i { display: block; height: 100%; background: var(--brand); }
  .empty { padding: 30px 18px; text-align: center; color: var(--ink-3); font-size: 13px; }
  .detail { margin-top: 18px; padding-bottom: 18px; }
  .loading { padding: 24px 18px; color: var(--ink-3); font-size: 13px; }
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
  .sign-list, .task-list { list-style: none; margin: 8px 0; padding: 0; }
  .sign-list li, .task-list li { display: flex; align-items: center; gap: 10px; padding: 7px 0; border-bottom: 1px solid var(--line); font-size: 12px; }
  .sign-list li span:first-child { min-width: 130px; }
  .task-list li .task-name { flex: 1; }
</style>
