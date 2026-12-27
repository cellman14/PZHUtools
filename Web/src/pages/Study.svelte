<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import {
    api, messageOf,
    type StudyCandidate, type StudyDetail, type StudyOverview, type StudyScanStatus,
    type StudySignRecord, type StudySummary, type StudyTeacherOverview,
  } from '../lib/api';
  import {
    demoStudyCandidates, demoStudyDetail, demoStudyOverview, demoStudyTeachers,
  } from '../lib/demo';
  import { formatMoment, formatStamp } from '../lib/format';

  export let demo = false;
  export let onNotify: (text: string) => void = () => {};

  type StudyFilter = 'active' | 'completed' | 'ended' | 'all';
  type ViewMode = 'course' | 'teacher';
  type CandidateView = 'term' | 'active' | 'completed' | 'ended' | 'unknown' | 'all';

  let overview: StudyOverview | null = null;
  let candidates: StudyCandidate[] = [];
  let status: StudyScanStatus | null = null;
  let teachers: StudyTeacherOverview | null = null;
  let detail: StudyDetail | null = null;
  let mode: ViewMode = 'course';
  let selected = '';
  let selectedSummary: StudySummary | null = null;
  let loadingDetail = false;
  let loadingTeachers = false;
  let detailError = '';
  let detailRequest = 0;
  let refreshing = false;
  let showAllTasks = false;
  let filter: StudyFilter = 'active';
  let selecting = false;
  let checked: Record<string, boolean> = {};
  let saving = false;
  let expandedTeacher = '';
  let awaitingScan = false;
  let scanPolls = 0;
  let candidateView: CandidateView = 'term';
  let expandedCandidate = '';

  onMount(() => {
    if (demo) {
      overview = demoStudyOverview;
      candidates = demoStudyCandidates;
      teachers = demoStudyTeachers;
      detail = demoStudyDetail;
      status = {
        confirmed: true, tracked: demoStudyOverview.items.length,
        tracked_ids: demoStudyOverview.items.map((item) => item.course_id),
        last_full_scan_at: demoStudyOverview.scanned_at,
        last_scan_at: demoStudyOverview.scanned_at, warning: '',
        running: false, scanning: false, scope: null, last_scope: 'tracked',
        done: 0, total: 0, course: null, last_run: demoStudyOverview.scanned_at,
      };
      return;
    }
    void loadAll();
    const timer = window.setInterval(() => {
      if (status?.scanning || awaitingScan) void pollStatus();
    }, 1500);
    return () => window.clearInterval(timer);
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

  async function loadCandidates(): Promise<void> {
    try {
      candidates = await api.studyCandidates();
    } catch (err) {
      onNotify(`读取课程列表失败：${messageOf(err)}`);
    }
  }

  async function loadTeachers(): Promise<void> {
    if (demo) {
      teachers = demoStudyTeachers;
      return;
    }
    loadingTeachers = true;
    try {
      teachers = await api.studyTeachers();
    } catch (err) {
      onNotify(`读取老师习惯失败：${messageOf(err)}`);
    } finally {
      loadingTeachers = false;
    }
  }

  async function loadAll(): Promise<void> {
    try {
      const [ov, st, cand] = await Promise.all([
        api.studyOverview(), api.studyStatus(), api.studyCandidates(),
      ]);
      overview = ov;
      status = st;
      candidates = cand;
      if (st.confirmed && mode === 'teacher') await loadTeachers();
      if (!st.confirmed && !st.scanning && !st.last_full_scan_at) await startScan();
    } catch (err) {
      onNotify(`读取学习统计失败：${messageOf(err)}`);
    }
  }

  async function pollStatus(): Promise<void> {
    try {
      const previous = status;
      const next = await api.studyStatus();
      status = next;
      if (awaitingScan) {
        scanPolls += 1;
        if (scanPolls > 40) {
          awaitingScan = false;
          onNotify('扫描状态等待超时，请稍后刷新页面');
        }
      }
      if (next.scanning) awaitingScan = false;
      // 触发扫描后可能要等启动延迟或线程排队，scanning 才会变成 true；
      // 也可能轮询时扫描已经结束。两种情况下都要靠 last_run 的变化收尾。
      const finished = (previous?.scanning && !next.scanning)
        || (awaitingScan && !next.scanning
          && !!next.last_run && next.last_run !== previous?.last_run);
      if (finished) {
        awaitingScan = false;
        await Promise.all([loadOverview(), loadCandidates()]);
        if (next.warning) onNotify(next.warning);
      }
    } catch {
      return;
    }
  }

  async function startScan(): Promise<void> {
    if (demo) {
      onNotify('演示数据不需要扫描');
      return;
    }
    awaitingScan = true;
    scanPolls = 0;
    try {
      const result = await api.studyScan();
      if (result.started) {
        onNotify('已开始在后台扫描全部课程');
        await pollStatus();
      } else {
        onNotify('已有扫描任务在运行，正在等待结果');
      }
    } catch (err) {
      awaitingScan = false;
      onNotify(`触发扫描失败：${messageOf(err)}`);
    }
  }

  function openSelection(): void {
    checked = {};
    const tracked = status?.tracked_ids ?? [];
    for (const item of candidates) checked[item.course_id] = tracked.includes(item.course_id);
    candidateView = candidates.some((item) => item.in_term && !item.ended) ? 'term' : 'all';
    expandedCandidate = '';
    selecting = true;
  }

  function checkGroup(items: StudyCandidate[], value: boolean): void {
    for (const item of items) checked[item.course_id] = value;
  }

  function checkedCount(): number {
    return Object.values(checked).filter(Boolean).length;
  }

  async function saveSelection(): Promise<void> {
    saving = true;
    try {
      const ids = Object.keys(checked).filter((id) => checked[id]);
      if (demo) {
        onNotify(`演示数据：已选择 ${ids.length} 门课程`);
      } else {
        const result = await api.studyTracked(ids);
        status = status ? {
          ...status, confirmed: true, tracked: result.saved, tracked_ids: ids,
        } : status;
        onNotify(`已保存 ${result.saved} 门跟踪课程`);
        await Promise.all([loadOverview(), loadTeachers()]);
      }
      selecting = false;
    } catch (err) {
      onNotify(`保存选择失败：${messageOf(err)}`);
    } finally {
      saving = false;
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
      if (result.started) awaitingScan = true;
      onNotify(result.started
        ? '已开始在后台更新所选课程；若学习通要求验证码，会保留旧快照'
        : '后台任务未装配，可打开课程详情手动刷新');
      window.setTimeout(() => void pollStatus(), 2000);
    } catch (err) {
      onNotify(`触发更新失败：${messageOf(err)}`);
    } finally {
      refreshing = false;
    }
  }

  function switchMode(next: ViewMode): void {
    mode = next;
    if (next === 'teacher' && teachers === null) void loadTeachers();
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

  async function refreshOne(): Promise<void> {
    if (!selectedSummary) return;
    if (demo) {
      onNotify('演示数据不需要刷新');
      return;
    }
    loadingDetail = true;
    detailError = '';
    try {
      const loaded = await api.studyRefreshDetail(selectedSummary.course_id);
      detail = loaded;
      selectedSummary = loaded.summary;
      await loadOverview();
    } catch (err) {
      detailError = messageOf(err);
      onNotify(`刷新课程失败：${detailError}`);
    } finally {
      loadingDetail = false;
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

  function isEnded(item: StudySummary): boolean {
    return item.ended === true;
  }

  function isCompleted(item: StudySummary): boolean {
    if (isEnded(item)) return false;
    // 只有存在任务点且全部完成才算已完成；没有任务点的活动/问卷课程不推断。
    return item.task_total > 0 && item.task_done >= item.task_total;
  }

  function countLabel(rows: Array<{ label: string; count: number }>): string {
    return rows.map((row) => `${row.label} ${row.count}`).join(' · ') || '无记录';
  }

  function timingText(phase: string, minutes: number | null): string {
    if (!phase || phase === '未匹配课表') return phase;
    if (minutes === null) return phase;
    if (phase === '课前') return `课前${minutes}分钟`;
    if (phase === '课后') return `课后${minutes}分钟`;
    return `课中${minutes}分钟`;
  }

  function timingLabel(row: StudySignRecord): string {
    return timingText(row.timing_phase, row.timing_minutes);
  }

  function lastLabel(value: string | null): string {
    return value ? formatMoment(new Date(value)) : '';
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
  $: termCandidates = candidates.filter((item) => item.in_term && !item.ended);
  $: otherActive = candidates.filter((item) => !item.ended && item.status === 'active' && !item.in_term);
  $: completedCandidates = candidates.filter((item) => item.status === 'completed');
  $: endedCandidates = candidates.filter((item) => item.status === 'ended');
  $: unknownCandidates = candidates.filter((item) => item.status === 'unknown');
  $: candidateTabs = [
    { key: 'term', label: '本学期', items: termCandidates },
    { key: 'active', label: '其他进行中', items: otherActive },
    { key: 'completed', label: '已完成', items: completedCandidates },
    { key: 'ended', label: '已结课', items: endedCandidates },
    { key: 'unknown', label: '未扫描', items: unknownCandidates },
    { key: 'all', label: '全部', items: candidates },
  ];
  $: visibleCandidates = candidateView === 'all'
    ? candidates
    : (candidateTabs.find((tab) => tab.key === candidateView)?.items ?? []);
  $: visibleTasks = detail
    ? (showAllTasks ? detail.task_points : detail.task_points.slice(0, 20))
    : [];
  $: summary = detail?.summary ?? selectedSummary;
  $: courseUrl = selectedSummary
    ? `https://mooc1.chaoxing.com/mycourse/studentcourse?courseId=${encodeURIComponent(selectedSummary.course_id)}&clazzid=${encodeURIComponent(selectedSummary.class_id)}`
    : '';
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
      {#if status?.confirmed}
        <div class="seg">
          <button class:active={mode === 'course'} on:click={() => switchMode('course')}>按课程</button>
          <button class:active={mode === 'teacher'} on:click={() => switchMode('teacher')}>按老师</button>
        </div>
      {/if}
      {#if status?.confirmed && mode === 'course'}
        <button class="btn" disabled={refreshing} on:click={refreshAll}>
          <Icon name="refresh" small />{refreshing ? '已触发' : '更新所选'}
        </button>
      {/if}
      {#if status?.confirmed}
        <button class="btn ghost" on:click={openSelection}>管理跟踪课程</button>
      {/if}
    </div>
  </div>

  {#if status && (!status.confirmed || selecting)}
    <div class="card setup">
      <div class="card-head">
        <div class="card-title"><h2>{status.confirmed ? '调整跟踪课程' : '选择要跟踪的课程'}</h2></div>
        {#if status.confirmed}
          <button class="btn ghost sm" on:click={() => (selecting = false)}><Icon name="x" small />取消</button>
        {/if}
      </div>
      <p class="muted">
        首次使用会扫描全部课程；默认先展示匹配到本学期课表或待办的课程。
        确认后只展示和抓取勾选的课程，已结课课程不会再被扫描。
      </p>

      {#if status.scanning}
        <div class="scan-box">
          <p>
            正在扫描全部课程：{status.done}/{status.total}
            {status.course ? ` · ${status.course}` : ''}
          </p>
          <div class="progress"><i style={`width:${status.total ? Math.round((status.done / status.total) * 100) : 0}%`}></i></div>
        </div>
      {:else}
        <button class="btn sm" on:click={startScan}>
          <Icon name="refresh" small />{candidates.length ? '重新扫描全部课程' : '扫描全部课程'}
        </button>
      {/if}

      <div class="filters candidate-filters">
        {#each candidateTabs as tab (tab.key)}
          {#if tab.items.length || tab.key === 'term' || tab.key === 'all'}
            <button class="btn sm ghost" class:active={candidateView === tab.key} aria-pressed={candidateView === tab.key}
              on:click={() => (candidateView = tab.key)}>{tab.label} {tab.items.length}</button>
          {/if}
        {/each}
        <span class="spacer"></span>
        <button class="btn ghost sm" on:click={() => checkGroup(visibleCandidates, true)}>全选本页</button>
        <button class="btn ghost sm" on:click={() => checkGroup(visibleCandidates, false)}>清空</button>
      </div>

      {#if visibleCandidates.length === 0}
        <p class="muted candidate-empty">这个分类下没有课程，可切换上方分类查看。</p>
      {:else}
        <div class="candidate-list">
          {#each visibleCandidates as item (item.course_id)}
            <div class="candidate-card" class:expanded={expandedCandidate === item.course_id}>
              <div class="candidate-row">
                <label class="candidate-check">
                  <input type="checkbox" bind:checked={checked[item.course_id]} />
                  <span class="candidate-name">{item.name}</span>
                </label>
                {#if item.teacher}<span class="muted candidate-teacher">{item.teacher}</span>{/if}
                {#if item.in_term}<span class="chip brand">本学期</span>{/if}
                {#if item.ended}<span class="chip quiet">已结课</span>
                {:else if item.status === 'completed'}<span class="chip quiet">已完成</span>
                {:else if item.status === 'unknown'}<span class="chip quiet">未扫描</span>{/if}
                <span class="candidate-brief">
                  任务点 {item.task_done}/{item.task_total}
                  · 签到 {item.sign_attended}/{item.sign_total}
                  · 作业 {item.work_done}/{item.work_total}
                </span>
                <button class="btn ghost sm" on:click={() => (expandedCandidate = expandedCandidate === item.course_id ? '' : item.course_id)}>
                  {expandedCandidate === item.course_id ? '收起' : '详情'}
                </button>
              </div>
              {#if expandedCandidate === item.course_id}
                <div class="candidate-detail">
                  <div class="mini-stats">
                    <div><small>任务点</small><strong>{item.task_done}/{item.task_total} · {item.task_percent}%</strong></div>
                    <div><small>签到出勤</small><strong>{item.sign_attended}/{item.sign_total} · {item.sign_percent}%</strong></div>
                    <div><small>作业</small><strong>{item.work_done}/{item.work_total}{item.work_total > 0 && item.work_score !== null ? ` · ${item.work_score} 分` : ''}</strong></div>
                    <div><small>任务点排名</small><strong>{item.task_rank !== null && item.class_size !== null ? `${item.task_rank}/${item.class_size}` : '—'}</strong></div>
                  </div>
                  <p class="muted candidate-meta">
                    课程 ID {item.course_id} · 班级 {item.class_id} · 快照 {item.scanned_at ? formatStamp(item.scanned_at) : '尚未扫描'}
                  </p>
                </div>
              {/if}
            </div>
          {/each}
        </div>
      {/if}

      {#if status.warning}
        <p class="warning">{status.warning}</p>
      {/if}
      <div class="setup-actions">
        <button class="btn primary" disabled={saving || status.scanning || checkedCount() === 0} on:click={saveSelection}>
          {saving ? '保存中…' : status.confirmed ? `保存选择（${checkedCount()}）` : `确认跟踪（${checkedCount()}）`}
        </button>
      </div>
    </div>
  {:else if mode === 'teacher'}
    <div class="card teacher-page">
      {#if loadingTeachers}
        <p class="loading">正在读取老师签到习惯…</p>
      {:else if !teachers || teachers.habits.length === 0}
        <div class="empty">
          还没有可分析的签到记录。可先「更新所选」抓取签到明细，或打开课程详情手动刷新。
        </div>
      {:else}
        <p class="muted summary-line">
          共 {teachers.habits.length} 位老师 · {teachers.sign_total} 次签到
          {teachers.unmatched ? ` · ${teachers.unmatched} 次未匹配课表` : ''}
        </p>
        <div class="teacher-grid">
          {#each teachers.habits as habit (habit.teacher)}
            <div class="teacher-card">
              <button class="teacher-toggle" on:click={() => (expandedTeacher = expandedTeacher === habit.teacher ? '' : habit.teacher)}>
                <div class="teacher-head">
                  <strong>{habit.teacher}</strong>
                  <span class="chip quiet">{habit.total} 次</span>
                </div>
                <p class="muted">课程：{habit.courses.join('、') || '未记录'}</p>
                <div class="chips">
                  {#each habit.methods as method}
                    <span class="chip violet">{method.label} × {method.count}</span>
                  {/each}
                </div>
                <div class="chips">
                  {#each habit.phases as phase}
                    <span class="chip blue">{phase.label} {phase.count}</span>
                  {/each}
                </div>
                <p class="muted timing">
                  {#if habit.typical_before_minutes !== null}课前常提前 {habit.typical_before_minutes} 分钟{/if}
                  {#if habit.typical_during_minutes !== null} · 课中约第 {habit.typical_during_minutes} 分钟{/if}
                  {#if habit.typical_after_minutes !== null} · 课后常延后 {habit.typical_after_minutes} 分钟{/if}
                  {#if habit.last} · 最近 {lastLabel(habit.last)}{/if}
                </p>
              </button>

              {#if expandedTeacher === habit.teacher}
                <div class="teacher-detail">
                  <p class="muted">常见开始时刻：{countLabel(habit.common_starts)}</p>
                  <p class="muted">签到状态：{countLabel(habit.statuses)}</p>
                  <div class="bars">
                    {#each habit.weekdays as row}
                      <div class="bar-row">
                        <span class="bar-label">{row.label}</span>
                        <span class="bar-track"><i style={`width:${(row.count / Math.max(1, ...habit.weekdays.map((r) => r.count))) * 100}%`}></i></span>
                        <span class="bar-value">{row.count}</span>
                      </div>
                    {/each}
                  </div>
                  <div class="chips">
                    {#each habit.periods as row}
                      <span class="chip quiet">{row.label} {row.count}</span>
                    {/each}
                  </div>
                  <ul class="sign-list">
                    {#each habit.recent as row, index (row.started_at + index)}
                      <li>
                        <span>{formatStamp(row.started_at)}</span>
                        <span class="muted">{row.course} · {row.name || row.sign_type}</span>
                        <span class="chip quiet">{timingText(row.timing_phase, row.timing_minutes)}</span>
                        <span class="chip" class:red={row.status === '缺勤'}>{row.status}</span>
                      </li>
                    {/each}
                  </ul>
                </div>
              {/if}
            </div>
          {/each}
        </div>
      {/if}
    </div>
  {:else}
    {#if !overview || overview.items.length === 0}
      <div class="card empty">
        还没有跟踪的课程。点「管理跟踪课程」勾选要分析的学习通课程。
      </div>
    {:else}
      <div class="filters">
        <button class="btn sm ghost" class:active={filter === 'active'} aria-pressed={filter === 'active'} on:click={() => (filter = 'active')}>进行中 {activeItems.length}</button>
        <button class="btn sm ghost" class:active={filter === 'completed'} aria-pressed={filter === 'completed'} on:click={() => (filter = 'completed')}>已完成 {completedItems.length}</button>
        <button class="btn sm ghost" class:active={filter === 'ended'} aria-pressed={filter === 'ended'} on:click={() => (filter = 'ended')}>已结课 {endedItems.length}</button>
        <button class="btn sm ghost" class:active={filter === 'all'} aria-pressed={filter === 'all'} on:click={() => (filter = 'all')}>全部 {overview.items.length}</button>
      </div>
      <p class="muted filter-note">已完成：存在任务点且全部完成；没有任务点的课程不推断为已完成。</p>

      {#if visibleItems.length === 0}
        <div class="card empty">当前筛选下没有课程，可切换上方筛选查看。</div>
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
          <div class="head-actions">
            <button class="btn ghost sm" on:click={refreshOne}><Icon name="refresh" small />刷新这门课</button>
            <button class="btn ghost sm" on:click={closeDetail}><Icon name="x" small />关闭</button>
          </div>
        </div>

        {#if loadingDetail}
          <p class="loading">正在读取任务点与签到明细…</p>
        {:else if detailError}
          <div class="detail-error">
            <p><strong>课程详情暂不可用</strong></p>
            <p class="muted">{detailError}</p>
            <p class="muted">可刷新登录态后重试，或稍后再打开。</p>
            <div class="error-actions">
              <button class="btn sm" on:click={retryDetail}><Icon name="refresh" small />重试</button>
              <a class="btn sm" href="#settings">刷新登录</a>
              {#if courseUrl}<a class="btn sm" href={courseUrl} target="_blank" rel="noreferrer">打开学习通</a>{/if}
            </div>
          </div>
        {/if}

        {#if detail?.warnings.length}
          <div class="detail-warning">
            {#each detail.warnings as warning}<p>{warning}</p>{/each}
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
              <p class="muted">这门课还没有签到记录，可点「刷新这门课」拉取。</p>
            {:else}
              {#each detail.habits as habit (habit.teacher)}
                <div class="habit">
                  <p><strong>{habit.teacher}</strong> · {habit.total} 次签到</p>
                  <div class="chips">
                    {#each habit.methods as method}<span class="chip violet">{method.label} × {method.count}</span>{/each}
                  </div>
                  <div class="chips">
                    {#each habit.phases as phase}<span class="chip blue">{phase.label} {phase.count}</span>{/each}
                  </div>
                  <p class="muted timing">
                    {#if habit.typical_before_minutes !== null}课前常提前 {habit.typical_before_minutes} 分钟{/if}
                    {#if habit.typical_during_minutes !== null} · 课中约第 {habit.typical_during_minutes} 分钟{/if}
                    {#if habit.typical_after_minutes !== null} · 课后常延后 {habit.typical_after_minutes} 分钟{/if}
                    {#if habit.last} · 最近 {lastLabel(habit.last)}{/if}
                  </p>
                </div>
              {/each}
              <ul class="sign-list">
                {#each detail.sign_records.slice(-8).reverse() as row (row.active_id)}
                  <li>
                    <span>{formatStamp(row.started_at)}</span>
                    <span class="muted">{row.teacher || '未记录'} · {row.name || row.sign_type}</span>
                    <span class="chip quiet">{timingLabel(row)}</span>
                    <span class="chip" class:red={row.status === '缺勤'}>{row.status}</span>
                  </li>
                {/each}
              </ul>
            {/if}
          </div>

          <div class="section">
            <h3>任务点明细</h3>
            {#if detail.task_points.length === 0}
              <p class="muted">官方统计没有返回任务点明细，可点「刷新这门课」重试。</p>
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
  .head-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .seg { display: inline-flex; padding: 2px; border-radius: 9px; background: var(--surface-2); }
  .seg button { border: 0; background: transparent; color: var(--ink-3); padding: 5px 12px; border-radius: 7px; font-size: 12px; cursor: pointer; }
  .seg button.active { background: var(--surface); color: var(--brand); box-shadow: var(--shadow-1); }
  .setup, .teacher-page { padding: 16px 18px 20px; }
  .setup h2 { font-size: 15px; margin: 0; }
  .scan-box { margin: 12px 0; padding: 10px 12px; border-radius: 9px; background: var(--surface-2); font-size: 12px; }
  .scan-box p { margin: 0 0 8px; }
  .candidate-filters { align-items: center; margin-top: 12px; }
  .candidate-filters .spacer { flex: 1; }
  .candidate-list { display: grid; gap: 6px; margin-top: 4px; }
  .candidate-card { border: 1px solid var(--line); border-radius: 9px; background: var(--surface); }
  .candidate-card.expanded { border-color: var(--line-2); background: var(--surface-2); }
  .candidate-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 8px 10px; font-size: 12px; }
  .candidate-check { display: flex; align-items: center; gap: 8px; flex: 1 1 200px; min-width: 0; cursor: pointer; }
  .candidate-name { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .candidate-teacher { color: var(--ink-3); font-size: 11px; }
  .candidate-brief { color: var(--ink-3); font-size: 11px; white-space: nowrap; }
  .candidate-detail { border-top: 1px solid var(--line); padding: 8px 10px 10px; }
  .mini-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 8px; }
  .mini-stats div { background: var(--surface); border-radius: 7px; padding: 7px 9px; display: flex; flex-direction: column; gap: 2px; }
  .mini-stats small { color: var(--ink-3); font-size: 10px; }
  .mini-stats strong { font-size: 12px; font-weight: 600; }
  .candidate-meta { margin: 8px 0 0; font-size: 10.5px; }
  .candidate-empty { margin: 14px 0; font-size: 12px; }
  .setup-actions { margin-top: 16px; display: flex; justify-content: flex-end; }
  .warning { margin: 12px 0 0; color: var(--amber, #b26a00); font-size: 12px; }
  .summary-line { margin: 0 0 12px; font-size: 12px; }
  .teacher-toggle { display: block; width: 100%; text-align: left; background: none; border: 0; padding: 0; cursor: pointer; color: inherit; font: inherit; }
  .teacher-detail { border-top: 1px dashed var(--line); margin-top: 10px; padding-top: 8px; }
  .habit { padding: 8px 0; border-bottom: 1px solid var(--line); }
  .habit p { margin: 4px 0; font-size: 12px; }
  .timing { font-size: 11px; }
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
  .bar-label { width: 34px; color: var(--ink-3); }
  .bar-track { flex: 1; height: 6px; border-radius: 4px; background: var(--surface-2); overflow: hidden; }
  .bar-track i { display: block; height: 100%; background: var(--brand); }
  .bar-value { width: 22px; text-align: right; color: var(--ink-3); }
  .chips { margin: 8px 0; }
  .teacher-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; }
  .teacher-card { border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; background: var(--surface-2); }
  .teacher-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .teacher-head strong { font-size: 13px; }
  .teacher-card .bars { margin: 8px 0; max-width: none; }
  .sign-list, .task-list { list-style: none; margin: 8px 0; padding: 0; }
  .sign-list li, .task-list li { display: flex; align-items: center; gap: 10px; padding: 7px 0; border-bottom: 1px solid var(--line); font-size: 12px; }
  .sign-list li span:first-child { min-width: 120px; }
  .task-list li .task-name { flex: 1; }
</style>
