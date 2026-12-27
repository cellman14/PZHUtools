<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import SchemaView from '../components/SchemaView.svelte';
  import { api, messageOf, type Message, type News, type Schedule, type ScheduleEvent, type SchemaPage, type Status, type Todo, type ToolRecord } from '../lib/api';
  import { demoCountdownCard } from '../lib/demo';
  import {
    addDays, currentWeek, dateKey, dueBucket, formatDue, formatMoment, formatStamp,
    minutesOf, parseTime, safeUrl, todayKey,
  } from '../lib/format';

  export let todos: Todo[] = [];
  export let messages: Message[] = [];
  export let news: News[] = [];
  export let schedule: Schedule | null = null;
  export let status: Status | null = null;
  export let lastSync: Date | null = null;
  export let tools: ToolRecord[] = [];
  export let demoMode = false;
  export let onGo: (page: string) => void = () => {};
  export let onNotify: (text: string) => void = () => {};
  export let onRefresh: () => Promise<string> = async () => '';

  type HomeCard = { id: string; title: string; schema: SchemaPage };

  let filter: 'all' | 'today' | 'week' = 'all';
  let refreshing = false;
  let now = new Date();
  let cards: HomeCard[] = [];
  let cardsKey = '';
  let cardsBusy = false;
  let actingCard = '';

  $: nowMinutes = now.getHours() * 60 + now.getMinutes();
  $: greeting = nowMinutes < 360 ? '凌晨好' : nowMinutes < 660 ? '早上好' : nowMinutes < 780 ? '中午好' : nowMinutes < 1080 ? '下午好' : '晚上好';
  $: todayDate = new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: 'long', day: 'numeric', weekday: 'long',
  }).format(now);

  function splitCourse(value: string): { name: string; teacher: string } {
    const parts = value.split(' · ');
    return { name: parts[0] ?? value, teacher: parts[1] ?? '' };
  }

  $: events = schedule?.weekly ?? [];
  $: weeks = Array.from(new Set(events.map((event) => event.week))).sort((a, b) => a - b);
  $: week = currentWeek(weeks, events, schedule?.week1_monday, now);
  $: todayEvents = events
    .filter((event) => event.date === todayKey(now))
    .sort((a, b) => minutesOf(a.time.split('-')[0]) - minutesOf(b.time.split('-')[0]));
  $: current = todayEvents.find((event) => {
    const [start, end] = event.time.split('-').map(minutesOf);
    return nowMinutes >= start && nowMinutes < end;
  }) ?? null;
  $: next = todayEvents.find((event) => minutesOf(event.time.split('-')[0]) > nowMinutes) ?? null;
  $: dayDone = todayEvents.length > 0 && !current && !next;
  $: tomorrowKey = dateKey(addDays(now, 1));
  $: tomorrow = events
    .filter((event) => event.date === tomorrowKey)
    .sort((a, b) => minutesOf(a.time.split('-')[0]) - minutesOf(b.time.split('-')[0]));
  $: target = current ?? next ?? (dayDone ? (tomorrow[0] ?? null) : null);
  $: targetTimes = target ? target.time.split('-') : ['', ''];
  $: duration = target ? minutesOf(targetTimes[1]) - minutesOf(targetTimes[0]) : 0;
  $: progress = current && target ? Math.max(0, Math.min(100, Math.round((nowMinutes - minutesOf(targetTimes[0])) / Math.max(1, duration) * 100))) : 0;
  $: remaining = current ? minutesOf(targetTimes[1]) - nowMinutes : 0;

  $: openTodos = todos;
  $: ranked = [...openTodos].sort((a, b) =>
    (parseTime(a.deadline)?.getTime() ?? Number.MAX_SAFE_INTEGER) -
    (parseTime(b.deadline)?.getTime() ?? Number.MAX_SAFE_INTEGER));
  $: visibleTodos = ranked
    .filter((todo) => {
      if (filter === 'all') return true;
      const bucket = dueBucket(todo.deadline, now);
      if (filter === 'today') return bucket === 'overdue' || bucket === 'today';
      return bucket === 'overdue' || bucket === 'today' || bucket === 'week';
    })
    .slice(0, 5);
  $: dueToday = openTodos.filter((todo) => dueBucket(todo.deadline, now) === 'today').length;
  $: unreadList = messages.filter((message) => message.unread);
  $: unread = unreadList.slice(0, 3);
  $: connected = status ? Object.values(status.accounts).filter((state) => state === 'logged_in').length : 0;
  $: sources = status?.providers.length ?? Object.keys(status?.accounts ?? {}).length;
  $: cardTools = tools.filter(
    (tool) => tool.state === 'enabled' && (tool.pages ?? []).some((page) => page.name === 'card'),
  );
  $: if (demoMode) {
    cards = [{ id: 'cellman14/exam-countdown', title: '考试倒计时', schema: demoCountdownCard }];
    cardsKey = 'demo';
  } else {
    void syncCards(cardTools);
  }

  function eventName(event: ScheduleEvent): string {
    return splitCourse(event.course).name;
  }

  function eventMeta(event: ScheduleEvent): string {
    const info = splitCourse(event.course);
    return [info.teacher, event.room].filter(Boolean).join(' · ') || '地点待定';
  }

  async function syncCards(list: ToolRecord[], force = false): Promise<void> {
    const key = list.map((tool) => tool.id).join('|');
    if (cardsBusy || (!force && key === cardsKey)) return;
    if (list.length === 0) {
      cards = [];
      cardsKey = '';
      return;
    }
    cardsBusy = true;
    try {
      const loaded: HomeCard[] = [];
      for (const tool of list) {
        const entry = (tool.pages ?? []).find((page) => page.name === 'card');
        if (!entry) continue;
        try {
          loaded.push({
            id: tool.id,
            title: entry.title || tool.name,
            schema: await api.toolPage(tool.id, 'card'),
          });
        } catch (error) {
          // 单个工具卡片失败不影响首页其他内容
        }
      }
      cards = loaded;
      cardsKey = key;
    } finally {
      cardsBusy = false;
    }
  }

  async function refreshCard(card: HomeCard): Promise<void> {
    if (cardsBusy || actingCard) return;
    try {
      const schema = await api.toolPage(card.id, 'card');
      cards = cards.map((item) => (item.id === card.id ? { ...item, schema } : item));
    } catch (error) {
      // 刷新失败保留旧卡片，等待定时刷新重试
    }
  }

  async function actCard(
    card: HomeCard,
    action: string,
    payload: Record<string, unknown> | null,
  ): Promise<void> {
    if (!action || actingCard) return;
    actingCard = card.id;
    try {
      const result = await api.toolAction(card.id, action, payload);
      const message = result.result?.message;
      if (message) onNotify(message);
      const schema = await api.toolPage(card.id, 'card');
      cards = cards.map((item) => (item.id === card.id ? { ...item, schema } : item));
    } catch (err) {
      onNotify(`操作失败：${messageOf(err)}`);
    } finally {
      actingCard = '';
    }
  }

  async function refresh(): Promise<void> {
    refreshing = true;
    try {
      onNotify(await onRefresh());
    } catch (err) {
      onNotify(`刷新失败：${messageOf(err)}`);
    } finally {
      refreshing = false;
    }
  }

  onMount(() => {
    const timer = window.setInterval(() => { now = new Date(); }, 30_000);
    const cardsTimer = window.setInterval(() => {
      if (!demoMode) void syncCards(cardTools, true);
    }, 60_000);
    const onVisible = () => {
      if (!demoMode && document.visibilityState === 'visible') void syncCards(cardTools, true);
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.clearInterval(timer);
      window.clearInterval(cardsTimer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  });
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">{todayDate}</p>
      <h1>{greeting}</h1>
      <p class="sub">
        {week ? `第 ${week} 教学周 · ` : ''}{todayEvents.length ? `今天 ${todayEvents.length} 节课` : '今天没有课'}{dueToday ? `，${dueToday} 项作业今天截止` : ''}{lastSync ? ` · 最近同步 ${formatMoment(lastSync)}` : ''}
      </p>
    </div>
    <div class="head-actions">
      <button class="btn" disabled={refreshing} on:click={refresh}><Icon name="refresh" />{refreshing ? '同步中' : '刷新'}</button>
      <button class="btn primary" on:click={() => onGo('tasks')}><Icon name="plus" />新建待办</button>
    </div>
  </div>

  <div class="today-grid">
    <div class="col-main">
      <section class="hero" aria-label="当前课程">
        <svg class="hero-art" viewBox="0 0 260 260" aria-hidden="true">
          <circle cx="200" cy="70" r="52" /><circle cx="200" cy="70" r="80" /><circle cx="200" cy="70" r="112" />
        </svg>
        <div class="hero-time">
          {#if target}
            <span class="t">{targetTimes[0]}</span><span class="t end">{targetTimes[1]}</span>
            <span class="dur">{Math.floor(duration / 60)} 小时 {duration % 60 ? `${duration % 60} 分` : ''}</span>
          {:else}
            <span class="t">—</span><span class="dur">暂无安排</span>
          {/if}
        </div>
        <div class="hero-body">
          {#if target}
            <div class="hero-kicker">
              {#if current}
                <span class="pill live">进行中</span>
              {:else if dayDone}
                <span class="pill">明天</span>
              {:else}
                <span class="pill">下一节</span>
              {/if}
              <span class="room"><Icon name="pin" small />{target.room || '地点待定'}</span>
            </div>
            <h2>{eventName(target)}</h2>
            <p class="hero-meta">{splitCourse(target.course).teacher || '任课教师'}{target.period ? ` · ${target.period}` : ''} · {dayDone ? '明天' : '今天'}</p>
            {#if current}
              <div class="hero-foot">
                <div class="progress"><i style={`width:${progress}%`}></i></div>
                <span class="hero-hint">还剩 {remaining} 分钟下课</span>
              </div>
            {/if}
          {:else}
            <div class="hero-kicker"><span class="chip">休息</span></div>
            <h2>今天没有安排</h2>
            <p class="hero-meta">去图书馆坐坐，或者整理一下这周的笔记。</p>
          {/if}
        </div>
      </section>

      <section class="card">
        <header class="card-head">
          <div class="card-title"><h2>今日课程</h2><span class="muted">{todayEvents.length} 节</span></div>
          <button class="link" on:click={() => onGo('schedule')}>周课表<Icon name="chevron-r" small /></button>
        </header>
        <ol class="timeline">
          {#if todayEvents.length === 0}
            <li class="tl-item"><div class="tl-time"></div><div class="tl-rail"><i></i></div><div class="tl-card" style="text-align:center;padding:26px 12px"><p style="color:var(--ink-3);font-size:12.5px">今天没有课，好好休息。</p></div></li>
          {:else}
            {#each todayEvents as event}
              <li class="tl-item" class:is-now={event === current} class:is-past={minutesOf(event.time.split('-')[1]) <= nowMinutes}>
                <div class="tl-time"><b>{event.time.split('-')[0]}</b><span>{event.time.split('-')[1]}</span></div>
                <div class="tl-rail"><i></i></div>
                <div class="tl-card">
                  <div class="tl-top"><h3>{eventName(event)}</h3>{#if event === current}<span class="chip brand">进行中</span>{/if}</div>
                  <p class="tl-meta">{eventMeta(event)}</p>
                </div>
              </li>
            {/each}
          {/if}
        </ol>
      </section>

      <section class="card">
        <header class="card-head">
          <div class="card-title"><h2>待办</h2><span class="count">{openTodos.length}</span></div>
          <div class="seg" role="tablist" aria-label="待办筛选">
            <button role="tab" aria-selected={filter === 'all'} on:click={() => (filter = 'all')}>全部</button>
            <button role="tab" aria-selected={filter === 'today'} on:click={() => (filter = 'today')}>今天</button>
            <button role="tab" aria-selected={filter === 'week'} on:click={() => (filter = 'week')}>本周</button>
          </div>
        </header>
        <ul class="task-list">
          {#if visibleTodos.length === 0}
            <li style="padding:26px;text-align:center;color:var(--ink-3);font-size:12.5px">没有待办，今天可以早点休息。</li>
          {:else}
            {#each visibleTodos as todo}
              {@const due = formatDue(todo.deadline, now)}
              <li class="task">
                <div>
                  <p class="task-title">{todo.title}</p>
                  <div class="task-meta">
                    <span class="chip" class:red={due.tone === 'red'} class:amber={due.tone === 'amber'}>{due.text}</span>
                    <span class="dot-sep"></span><span>{todo.course || (todo.kind === 'exam' ? '考试' : '作业')}</span>
                  </div>
                </div>
              </li>
            {/each}
          {/if}
        </ul>
        <footer class="card-foot"><button class="link" on:click={() => onGo('tasks')}>查看全部<Icon name="chevron-r" small /></button></footer>
      </section>
    </div>

    <aside class="col-rail">
      {#each cards as card (card.id)}
        <section class="card">
          <header class="card-head">
            <div class="card-title"><h2>{card.title}</h2></div>
          </header>
          <div class="home-card-body">
            <SchemaView
              blocks={card.schema.blocks}
              busy={actingCard === card.id}
              onAct={(action, payload) => actCard(card, action, payload)}
              onCountdownEnd={() => void refreshCard(card)}
            />
          </div>
        </section>
      {/each}

      <section class="card">
        <header class="card-head">
          <div class="card-title"><h2>未读消息</h2><span class="badge">{unreadList.length}</span></div>
          <button class="link" on:click={() => onGo('messages')}>全部<Icon name="chevron-r" small /></button>
        </header>
        <ul class="msg-list">
          {#each unread as message}
            <li><button class="msg-row" data-unread="true" on:click={() => onGo('messages')}>
              <span class="unread"></span>
              <span><span class="ttl">{message.title}</span><p><span class="src src-chaoxing">{message.sender}</span> · {formatStamp(message.sent_at)}</p></span>
            </button></li>
          {:else}
            <li style="padding:22px 18px;color:var(--ink-3);font-size:12px">没有未读消息。</li>
          {/each}
        </ul>
      </section>

      <section class="card">
        <header class="card-head"><div class="card-title"><h2>校园公告</h2></div><button class="link" on:click={() => onGo('messages')}>更多<Icon name="chevron-r" small /></button></header>
        <ul class="news-list">
          {#each news.slice(0, 3) as item}
            {@const href = safeUrl(item.url)}
            <li class="news-item">
              {#if href}
                <a class="news-link" href={href} target="_blank" rel="noopener noreferrer" title="在新标签页查看原文">
                  <h3>{item.title}</h3>
                  <p>{item.department ?? item.channel} · {formatStamp(item.published_at)}</p>
                </a>
              {:else}
                <button class="news-link" on:click={() => onGo('messages')}>
                  <h3>{item.title}</h3>
                  <p>{item.department ?? item.channel} · {formatStamp(item.published_at)}</p>
                </button>
              {/if}
            </li>
          {:else}
            <li class="news-item"><p>暂无公告</p></li>
          {/each}
        </ul>
      </section>

      <section class="card quick">
        <h2>快捷工具</h2>
        <div class="chips">
          <button class="quick-chip" on:click={() => onNotify('空教室查询 · 需先安装社区工具')}><Icon name="calendar" small />空教室</button>
          <button class="quick-chip" on:click={() => onNotify('绩点计算器 · 需先安装社区工具')}><Icon name="task" small />绩点</button>
          <button class="quick-chip" on:click={() => onGo('tools')}><Icon name="tools" small />全部工具</button>
        </div>
      </section>
      <p class="muted" style="padding:0 4px">已连接 {connected} / {sources} 个来源 · 数据仅保存在本机</p>
    </aside>
  </div>
</section>
