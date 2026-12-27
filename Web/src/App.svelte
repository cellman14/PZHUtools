<script lang="ts">
  import { onMount } from 'svelte';
  import Sprite from './components/Sprite.svelte';
  import Icon from './components/Icon.svelte';
  import brandLogo from './assets/pzhutools.svg';
  import Today from './pages/Today.svelte';
  import SchedulePage from './pages/Schedule.svelte';
  import TasksPage from './pages/Tasks.svelte';
  import MessagesPage from './pages/Messages.svelte';
  import LinksPage from './pages/Links.svelte';
  import GradesPage from './pages/Grades.svelte';
  import ToolEmbedPage from './pages/ToolEmbed.svelte';
  import ToolNavItem from './components/ToolNavItem.svelte';
  import ToolsPage from './pages/Tools.svelte';
  import StudyPage from './pages/Study.svelte';
  import SettingsPage from './pages/Settings.svelte';
  import {
    api, messageOf, waitRefreshDone,
    type Course, type Message, type News, type RefreshResult, type Schedule, type Status, type Todo, type ToolRecord,
  } from './lib/api';
  import {
    demoStatus, demoTodos, demoMessages, demoNews, demoCourses, demoSchedule, demoTools,
  } from './lib/demo';
  import { THEME_PACKS, applyPack, savedPack } from './lib/theme';
  import { formatClock } from './lib/format';
  import { readMap, writeMap } from './lib/store';
  import { EMBED_GROUP_LABELS, embedEntries, entriesInGroup, splitEntries, toolHash, toolIdFromHash } from './lib/tools';

  const PAGES: Record<string, string> = {
    today: '今日', schedule: '课表', tasks: '待办', messages: '消息', grades: '成绩',
    links: '校内导航', tools: '工具箱', more: '更多工具', tool: '工具页面',
    study: '学习统计', settings: '设置',
  };
  const PAGE_ICONS: Record<string, string> = {
    today: 'today', schedule: 'calendar', tasks: 'task', messages: 'inbox', grades: 'score',
    links: 'pin', tools: 'tools', more: 'more', tool: 'tools', study: 'chart', settings: 'settings',
  };
  /** 框架内置页面：始终出现在搜索面板里；`tool` 与 `more` 由工具状态决定，单独处理。 */
  const FIXED_PAGES = ['today', 'schedule', 'tasks', 'messages', 'grades', 'study', 'links', 'tools', 'settings'];
  const TABS = ['today', 'schedule', 'tasks', 'messages', 'tools'];
  /** 旧链接 `#convert` 指向的示例工具；现在由清单的 `[presentation]` 提供入口。 */
  const LEGACY_CONVERT_TOOL = 'pzhutools/toolbox';
  const demo = new URLSearchParams(location.search).has('demo');

  function savedMode(): 'system' | 'light' | 'dark' {
    try {
      const value = localStorage.getItem('pz.theme');
      return value === 'light' || value === 'dark' ? value : 'system';
    } catch (error) {
      return 'system';
    }
  }

  function savedCollapsed(): boolean {
    try {
      return localStorage.getItem('pz.sidebar') === 'collapsed';
    } catch (error) {
      return false;
    }
  }

  let page = 'today';
  let mode: 'system' | 'light' | 'dark' = savedMode();
  let themeSynced = false;
  let systemDark = matchMedia('(prefers-color-scheme: dark)').matches;
  let pack = savedPack();
  let status: Status | null = null;
  let todos: Todo[] = [];
  let messages: Message[] = [];
  let news: News[] = [];
  let courses: Course[] = [];
  let schedule: Schedule | null = null;
  let tools: ToolRecord[] = [];
  let loading = true;
  let error = '';
  let lastSync: Date | null = null;
  let read: Record<string, boolean> = readMap('pz.read');
  let hiddenTodos: Record<string, boolean> = readMap('pz.hiddenTodos');
  let toasts: Array<{ id: number; text: string; undo?: () => void }> = [];
  let paletteOpen = false;
  let paletteQuery = '';
  let paletteIndex = 0;
  let drawerOpen = false;
  let collapsed = savedCollapsed();
  let toastId = 0;
  /** 当前打开的工具独立页面：`page === 'tool'` 时有效。 */
  let activeTool = '';

  $: entries = embedEntries(tools);
  $: grouped = splitEntries(entries);
  $: activeEntry = entries.find((entry) => entry.toolId === activeTool) ?? null;
  $: communityVisible = entriesInGroup(grouped.inline, 'community').length > 0;
  $: messagesView = messages.map((m) => (m.unread && read[m.id] ? { ...m, unread: false } : m));
  $: unreadCount = messagesView.filter((m) => m.unread).length;
  $: visibleTodos = todos.filter((todo) => !hiddenTodos[todo.id]);
  $: hiddenTodoList = todos.filter((todo) => hiddenTodos[todo.id]);
  $: openTodos = visibleTodos;
  $: paletteItems = buildPalette(paletteQuery, courses, tools);
  $: expiredProviders = status
    ? (status.providers ?? []).filter((p) => status.accounts[p.id] === 'expired').map((p) => p.label)
    : [];
  $: refreshFailures = status?.refresh?.targets
    ? Object.entries(status.refresh.targets)
        .filter(([, state]) => state.failures > 0 && state.last_error)
        .map(([name, state]) => `${name}(${state.last_error})`)
    : [];
  $: dark = mode === 'dark' || (mode === 'system' && systemDark);
  $: applyTheme(mode, pack, dark);
  $: paletteQuery, (paletteIndex = 0);
  $: if (paletteIndex >= paletteItems.length) paletteIndex = 0;

  function pageTitle(): string {
    if (page === 'tool') return activeEntry?.label ?? tools.find((tool) => tool.id === activeTool)?.name ?? PAGES.tool;
    return PAGES[page] ?? PAGES.today;
  }

  function go(next: string): void {
    const toolId = toolIdFromHash(next);
    if (!toolId && !FIXED_PAGES.includes(next) && !(next === 'more' && grouped.overflow.length > 0)) return;
    page = toolId ? 'tool' : next;
    activeTool = toolId;
    drawerOpen = false;
    paletteOpen = false;
    if (location.hash !== `#${next}`) history.replaceState(null, '', `#${next}`);
    document.title = `${pageTitle()} · 攀大工具箱`;
    window.scrollTo(0, 0);
    // 工具状态可能在其它页面被改变，进入工具相关页面前同步一次入口。
    if (!demo && (page === 'tool' || page === 'tools')) void refreshTools();
  }

  /** 把地址栏的 hash 解析成页面：旧链接 `#convert` 转到示例工具的通用入口。 */
  function resolveHash(hash: string): string {
    const key = hash.replace(/^#/, '');
    return key === 'convert' ? toolHash(LEGACY_CONVERT_TOOL) : key;
  }

  function onHash(): void {
    go(resolveHash(location.hash));
  }

  function applyTheme(current: string, id: string, isDark: boolean): void {
    document.documentElement.dataset.theme = isDark ? 'dark' : 'light';
    applyPack(id);
    try { localStorage.setItem('pz.theme', current); } catch (error) { /* 隐私模式下忽略 */ }
  }

  function setMode(next: 'system' | 'light' | 'dark'): void {
    if (next === mode) return;
    mode = next;
    if (!demo) {
      api.saveSettings({ theme: next }).catch((err) => notify(`主题已在本机切换，服务端保存失败：${messageOf(err)}`));
    }
  }

  function setPack(id: string): void {
    if (!THEME_PACKS[id]) return;
    pack = id;
    notify(`已应用主题 · ${THEME_PACKS[id].name}`);
  }

  function toggleSidebar(): void {
    collapsed = !collapsed;
    try { localStorage.setItem('pz.sidebar', collapsed ? 'collapsed' : 'expanded'); } catch (error) { /* 隐私模式下忽略 */ }
  }

  function notify(text: string, undo?: () => void): void {
    const id = ++toastId;
    toasts = [...toasts, { id, text, undo }];
    window.setTimeout(() => {
      toasts = toasts.filter((t) => t.id !== id);
    }, 3200);
  }

  function markRead(id: string): void {
    if (read[id]) return;
    read = { ...read, [id]: true };
    writeMap('pz.read', read);
  }

  function markAllRead(): void {
    const next = { ...read };
    messages.forEach((m) => { next[m.id] = true; });
    read = next;
    writeMap('pz.read', read);
    notify('全部标为已读');
  }

  function hideTodo(id: string): void {
    const todo = todos.find((item) => item.id === id);
    if (!todo || hiddenTodos[id]) return;
    hiddenTodos = { ...hiddenTodos, [id]: true };
    writeMap('pz.hiddenTodos', hiddenTodos);
    const short = todo.title.length > 16 ? `${todo.title.slice(0, 16)}…` : todo.title;
    notify(`已屏蔽「${short}」`, () => restoreTodo(id));
  }

  function restoreTodo(id: string): void {
    if (!hiddenTodos[id]) return;
    const next = { ...hiddenTodos };
    delete next[id];
    hiddenTodos = next;
    writeMap('pz.hiddenTodos', next);
    notify('已恢复显示该作业');
  }

  function buildPalette(query: string, courseList: Course[], toolList: ToolRecord[]): Array<{ label: string; hint: string; icon: string; act: () => void }> {
    const items: Array<{ label: string; hint: string; icon: string; act: () => void }> =
      FIXED_PAGES.map((key) => ({
        label: PAGES[key], hint: '页面', icon: PAGE_ICONS[key], act: () => go(key),
      }));
    if (grouped.overflow.length > 0) {
      items.push({ label: PAGES.more, hint: '页面', icon: PAGE_ICONS.more, act: () => go('more') });
    }
    courseList.forEach((course) => items.push({
      label: course.name, hint: course.room ?? '课程', icon: 'calendar', act: () => go('schedule'),
    }));
    // 有独立页面的工具直接打开它的页面，其余工具仍只去工具箱（D15：工具箱不放页面入口）。
    const embeddable = new Set(entries.map((entry) => entry.toolId));
    toolList.forEach((tool) => items.push({
      label: tool.name ?? tool.id,
      hint: embeddable.has(tool.id) ? '工具页面' : '工具箱',
      icon: embeddable.has(tool.id) ? (tool.presentation?.icon ?? 'tools') : 'tools',
      act: () => go(embeddable.has(tool.id) ? toolHash(tool.id) : 'tools'),
    }));
    const key = query.trim().toLowerCase();
    return key ? items.filter((i) => (i.label + i.hint).toLowerCase().includes(key)) : items.slice(0, 9);
  }

  function runPalette(): void {
    const item = paletteItems[paletteIndex];
    if (!item) return;
    paletteOpen = false;
    paletteQuery = '';
    item.act();
  }

  function openPalette(): void {
    paletteQuery = '';
    paletteIndex = 0;
    paletteOpen = true;
  }

  function onKeydown(event: KeyboardEvent): void {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (paletteOpen) paletteOpen = false;
      else openPalette();
      return;
    }
    if (event.key === 'Escape') {
      paletteOpen = false;
      drawerOpen = false;
    }
  }

  function onPaletteKey(event: KeyboardEvent): void {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      paletteIndex = Math.min(paletteIndex + 1, paletteItems.length - 1);
    }
    if (event.key === 'ArrowUp') {
      event.preventDefault();
      paletteIndex = Math.max(paletteIndex - 1, 0);
    }
    if (event.key === 'Enter') { event.preventDefault(); runPalette(); }
    if (event.key === 'Escape') paletteOpen = false;
  }

  async function load(): Promise<void> {
    loading = true;
    if (demo) {
      status = demoStatus; todos = demoTodos; messages = demoMessages; news = demoNews;
      courses = demoCourses; schedule = demoSchedule; tools = demoTools;
      error = '';
      lastSync = new Date();
      loading = false;
      return;
    }
    let synced = false;
    try {
      status = await api.status();
      error = '';
      synced = true;
    } catch (err) {
      status = null;
      error = '本机服务尚未就绪，界面显示的是空数据。';
    }
    const [todoList, messageList, scheduleData, courseList, newsList, toolList, settings] = await Promise.all([
      api.todos().catch(() => [] as Todo[]),
      api.messages().catch(() => [] as Message[]),
      api.schedule().catch(() => null),
      api.courses().catch(() => [] as Course[]),
      api.news().catch(() => [] as News[]),
      api.tools().catch(() => [] as ToolRecord[]),
      api.settings().catch(() => null),
    ]);
    todos = todoList;
    messages = messageList;
    schedule = scheduleData;
    courses = courseList;
    news = newsList;
    tools = toolList;
    if (synced) lastSync = new Date();
    if (!themeSynced && settings
      && (settings.theme === 'system' || settings.theme === 'light' || settings.theme === 'dark')) {
      themeSynced = true;
      if (settings.theme !== mode) mode = settings.theme;
    }
    loading = false;
  }

  async function pollStatus(): Promise<void> {
    if (demo || document.hidden) return;
    try {
      status = await api.status();
    } catch (err) {
      // 轮询失败保留上次状态，不把整个界面打成「未连接」。
    }
  }

  async function refreshTools(): Promise<void> {
    if (demo) {
      tools = demoTools;
      return;
    }
    try {
      tools = await api.tools();
    } catch (err) {
      notify(`工具列表刷新失败：${messageOf(err)}`);
    }
  }

  async function kickRefresh(targets: string[], force: boolean): Promise<RefreshResult> {
    if (demo) {
      await load();
      return { started: true, targets };
    }
    const result = await api.refreshData(targets, force);
    if (result.started) {
      waitRefreshDone(result.targets, () => { void load(); });
    }
    return result;
  }

  async function refreshToday(): Promise<string> {
    const result = await kickRefresh(['todos', 'messages', 'schedule', 'news'], true);
    return result.started ? '已开始后台刷新，完成后自动更新' : (result.reason ?? '刚刚刷新过，稍后再试');
  }

  async function refreshTodos(): Promise<string> {
    const result = await kickRefresh(['todos'], true);
    return result.started ? '已开始后台刷新，完成后自动更新' : (result.reason ?? '刚刚刷新过，稍后再试');
  }

  async function refreshSchedule(force: boolean): Promise<string> {
    const result = await kickRefresh(['schedule', 'courses'], force);
    if (!result.started) return result.reason ?? '刚刚刷新过，稍后再试';
    return '已开始后台刷新课表';
  }

  onMount(() => {
    // 完成状态已改为跟随学习通同步，清掉旧版本残留在本地的勾选。
    try { localStorage.removeItem('pz.done'); } catch (error) { /* 隐私模式下忽略 */ }
    const hash = location.hash;
    if (hash) go(resolveHash(hash));
    else go('today');
    void load();
    const statusTimer = window.setInterval(() => { void pollStatus(); }, 30000);
    const onVisible = () => { if (!document.hidden) void pollStatus(); };
    document.addEventListener('visibilitychange', onVisible);
    const media = matchMedia('(prefers-color-scheme: dark)');
    const onChange = () => (systemDark = media.matches);
    media.addEventListener('change', onChange);
    window.addEventListener('hashchange', onHash);
    window.addEventListener('keydown', onKeydown);
    return () => {
      window.clearInterval(statusTimer);
      document.removeEventListener('visibilitychange', onVisible);
      media.removeEventListener('change', onChange);
      window.removeEventListener('hashchange', onHash);
      window.removeEventListener('keydown', onKeydown);
    };
  });
</script>

<svelte:head>
  <link rel="icon" type="image/svg+xml" href={brandLogo} />
</svelte:head>

<Sprite />
<a class="skip" href="#view">跳到主要内容</a>

{#if drawerOpen}
  <div class="scrim" on:click={() => (drawerOpen = false)} role="presentation"></div>
{/if}

<div class="app" class:nav-collapsed={collapsed}>
  <aside class="sidebar" class:is-open={drawerOpen}>
    <div class="side-head">
      <a class="brand" href="#today" on:click|preventDefault={() => go('today')}>
        <span class="brand-mark"><img src={brandLogo} alt="" /></span>
        <span class="brand-text"><strong>攀大工具箱</strong><em>PZHUTOOLS</em></span>
      </a>
      <button class="icon-btn sm side-toggle" aria-label="折叠侧边栏" title="折叠侧边栏" aria-expanded={!collapsed} on:click={toggleSidebar}>
        <Icon name="panel" />
      </button>
    </div>
    <nav class="nav" aria-label="主导航">
      <p class="nav-label">学习</p>
      <button class="nav-item" aria-current={page === 'today' ? 'page' : undefined} on:click={() => go('today')}>
        <Icon name="today" />今日
      </button>
      <button class="nav-item" aria-current={page === 'schedule' ? 'page' : undefined} on:click={() => go('schedule')}>
        <Icon name="calendar" />课表
      </button>
      <button class="nav-item" aria-current={page === 'tasks' ? 'page' : undefined} on:click={() => go('tasks')}>
        <Icon name="task" />待办{#if openTodos.length}<span class="nav-badge">{openTodos.length}</span>{/if}
      </button>
      <button class="nav-item" aria-current={page === 'messages' ? 'page' : undefined} on:click={() => go('messages')}>
        <Icon name="inbox" />消息{#if unreadCount}<span class="nav-badge">{unreadCount}</span>{/if}
      </button>
      <button class="nav-item" aria-current={page === 'grades' ? 'page' : undefined} on:click={() => go('grades')}>
        <Icon name="score" />成绩
      </button>
      <button class="nav-item" aria-current={page === 'study' ? 'page' : undefined} on:click={() => go('study')}>
        <Icon name="chart" />学习统计
      </button>
      <p class="nav-label">校园</p>
      <button class="nav-item" aria-current={page === 'links' ? 'page' : undefined} on:click={() => go('links')}>
        <Icon name="pin" />校内导航
      </button>
      {#each entriesInGroup(grouped.inline, 'campus') as entry (entry.toolId)}
        <ToolNavItem {entry} active={page === 'tool' && activeTool === entry.toolId} onGo={go} />
      {/each}
      {#if communityVisible}
        <p class="nav-label">{EMBED_GROUP_LABELS.community}</p>
        {#each entriesInGroup(grouped.inline, 'community') as entry (entry.toolId)}
          <ToolNavItem {entry} active={page === 'tool' && activeTool === entry.toolId} onGo={go} />
        {/each}
      {/if}
      <p class="nav-label">{EMBED_GROUP_LABELS.platform}</p>
      {#each entriesInGroup(grouped.inline, 'platform') as entry (entry.toolId)}
        <ToolNavItem {entry} active={page === 'tool' && activeTool === entry.toolId} onGo={go} />
      {/each}
      <button class="nav-item" aria-current={page === 'tools' ? 'page' : undefined} on:click={() => go('tools')}>
        <Icon name="tools" />工具箱{#if tools.length || status?.tools}<span class="nav-badge quiet">{tools.length || status?.tools}</span>{/if}
      </button>
      {#if grouped.overflow.length > 0}
        <button class="nav-item" aria-current={page === 'more' ? 'page' : undefined} on:click={() => go('more')}>
          <Icon name="more" />{PAGES.more}<span class="nav-badge quiet">{grouped.overflow.length}</span>
        </button>
      {/if}
      <button class="nav-item" aria-current={page === 'settings' ? 'page' : undefined} on:click={() => go('settings')}>
        <Icon name="settings" />设置
      </button>
    </nav>
  </aside>

  <div class="main">
    <header class="topbar">
      <div class="mini-head">
        <button class="brand-mark mini-mark" aria-label="回到今日" title="回到今日" on:click={() => go('today')}>
          <img src={brandLogo} alt="" />
        </button>
        <div class="side-pill">
          <button class="icon-btn sm" aria-label="展开侧边栏" title="展开侧边栏" aria-expanded={!collapsed} on:click={toggleSidebar}>
            <Icon name="panel" small />
          </button>
          <button class="icon-btn sm" aria-label="搜索" title="搜索" on:click={openPalette}>
            <Icon name="search" small />
          </button>
        </div>
      </div>
      <button class="icon-btn menu-btn" aria-label="打开导航" aria-expanded={drawerOpen} on:click={() => (drawerOpen = true)}>
        <Icon name="menu" />
      </button>
      <div class="crumb"><span>平台</span><Icon name="chevron-r" small /><strong>{pageTitle()}</strong></div>
      <button class="search" on:click={openPalette} aria-label="搜索">
        <Icon name="search" small /><span>搜索课程、待办、工具</span><kbd>Ctrl K</kbd>
      </button>
      <div class="top-actions">
        <button class="sync-pill" class:bad={expiredProviders.length > 0} title={expiredProviders.length ? '登录已失效，点击前往账号设置' : '同步状态'} on:click={() => expiredProviders.length ? go('settings') : undefined}>
          <span class="dot"></span>{expiredProviders.length ? '登录失效' : error ? '未连接' : loading ? '同步中' : lastSync ? `已同步 ${formatClock(lastSync)}` : '未同步'}
        </button>
        <button class="icon-btn" aria-label="切换深色模式" on:click={() => setMode(dark ? 'light' : 'dark')}>
          <Icon name={dark ? 'today' : 'moon'} />
        </button>
        <button class="icon-btn" aria-label="通知" on:click={() => go('messages')}><Icon name="bell" /></button>
        <button class="avatar" aria-label="设置" on:click={() => go('settings')}><Icon name="user" small /></button>
      </div>
    </header>

    <main class="view" id="view">
      {#if error}<div class="note-card" style="margin-bottom:16px">{error}</div>{/if}
      {#if expiredProviders.length}
        <div class="auth-alert" role="alert">
          <Icon name="bell" small />
          <span>登录已失效：<strong>{expiredProviders.join('、')}</strong>，后台同步已暂停。请刷新登录态或重新登录，以免漏收消息。</span>
          <button class="link" on:click={() => go('settings')}>去处理</button>
        </div>
      {:else if refreshFailures.length}
        <div class="auth-alert warn" role="status">
          <Icon name="bell" small />
          <span>后台同步失败：{refreshFailures.join('、')}。旧快照仍可查看，稍后会自动重试。</span>
          <button class="link" on:click={() => go('settings')}>查看状态</button>
        </div>
      {/if}
      {#if page === 'today'}
        <Today
          todos={visibleTodos} messages={messagesView} {news} {schedule} {status} {lastSync} {tools}
          demoMode={demo}
          onGo={go} onNotify={notify} onRefresh={refreshToday}
        />
      {:else if page === 'schedule'}
        <SchedulePage {schedule} {courses} onNotify={notify} onRefresh={refreshSchedule} />
      {:else if page === 'tasks'}
        <TasksPage
          todos={visibleTodos} hiddenTodos={hiddenTodoList} onNotify={notify} {lastSync} onRefresh={refreshTodos}
          onHideTodo={hideTodo} onRestoreTodo={restoreTodo}
        />
      {:else if page === 'messages'}
        <MessagesPage {messagesView} {news} {lastSync} onRead={markRead} onReadAll={markAllRead} />
      {:else if page === 'grades'}
        <GradesPage {tools} onGo={go} onNotify={notify} />
      {:else if page === 'links'}
        <LinksPage {tools} onGo={go} onNotify={notify} />
      {:else if page === 'tool'}
        <ToolEmbedPage toolId={activeTool} {tools} demoMode={demo} onGo={go} onReload={refreshTools} />
      {:else if page === 'more'}
        <section class="page is-active">
          <div class="page-head">
            <div>
              <p class="eyebrow">{EMBED_GROUP_LABELS.platform}</p>
              <h1>{PAGES.more}</h1>
              <p class="sub">同一分组的入口较多时，其余工具收纳在这里。</p>
            </div>
          </div>
          <div class="tool-grid">
            {#each grouped.overflow as entry (entry.toolId)}
              <button class="card tool-more-card" on:click={() => go(toolHash(entry.toolId))}>
                <span class="tool-icon c5"><Icon name={entry.icon} /></span>
                <span class="tool-title">
                  <h3>{entry.label}</h3>
                  <p>{EMBED_GROUP_LABELS[entry.group] ?? entry.group} · {entry.toolId}</p>
                </span>
                <Icon name="chevron-r" small />
              </button>
            {/each}
          </div>
        </section>
      {:else if page === 'tools'}
        <ToolsPage {tools} {status} onNotify={notify} onReload={refreshTools} />
      {:else if page === 'study'}
        <StudyPage {demo} onNotify={notify} />
      {:else if page === 'settings'}
        <SettingsPage {mode} {pack} {status} onMode={setMode} onPack={setPack} onNotify={notify} onRefresh={load} />
      {/if}
    </main>
  </div>

  <nav class="tabbar" aria-label="移动端导航">
    {#each TABS as key}
      <button class="tab" aria-current={page === key ? 'page' : undefined} on:click={() => go(key)}>
        <Icon name={PAGE_ICONS[key]} />{PAGES[key]}
      </button>
    {/each}
  </nav>
</div>

{#if paletteOpen}
  <div class="palette">
    <div class="palette-scrim" on:click={() => (paletteOpen = false)} role="presentation"></div>
    <div class="palette-box" role="dialog" aria-modal="true" aria-label="搜索">
      <div class="palette-input">
        <Icon name="search" />
        <input bind:value={paletteQuery} on:keydown={onPaletteKey} placeholder="搜索页面、课程或工具…" autocomplete="off" />
        <kbd>Esc</kbd>
      </div>
      <div class="palette-list">
        {#if paletteItems.length === 0}
          <p class="p-empty">没有找到匹配项</p>
        {:else}
          {#each paletteItems as item, index}
            <button class="p-item" data-active={index === paletteIndex} on:click={() => { paletteIndex = index; runPalette(); }}>
              <Icon name={item.icon} />{item.label}<small>{item.hint}</small>
            </button>
          {/each}
        {/if}
      </div>
      <div class="palette-foot"><span>↑↓ 选择</span><span>Enter 打开</span><span>Esc 关闭</span></div>
    </div>
  </div>
{/if}

<div class="toasts" role="status" aria-live="polite">
  {#each toasts as toast (toast.id)}
    <div class="toast">
      <span>{toast.text}</span>
      {#if toast.undo}<button on:click={() => { toast.undo?.(); toasts = toasts.filter((t) => t.id !== toast.id); }}>撤销</button>{/if}
    </div>
  {/each}
</div>
