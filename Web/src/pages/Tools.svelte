<script lang="ts">
  import Icon from '../components/Icon.svelte';
  import SchemaView from '../components/SchemaView.svelte';
  import { api, messageOf, type SchemaPage, type Status, type ToolRecord } from '../lib/api';

  export let tools: ToolRecord[] = [];
  export let status: Status | null = null;
  export let onNotify: (text: string) => void = () => {};
  export let onReload: () => Promise<void> = async () => {};

  const demoMode = new URLSearchParams(location.search).has('demo');

  const STATE_LABELS: Record<string, string> = {
    enabled: '已启用',
    disabled: '已停用',
    failed: '故障',
    invalid: '清单无效',
    loaded: '已加载',
    validated: '已校验',
    discovered: '已发现',
  };
  const TOOL_ICONS: Record<string, { icon: string; c: number }> = {
    timetable: { icon: 'calendar', c: 1 },
    tasks: { icon: 'task', c: 2 },
    inbox: { icon: 'inbox', c: 3 },
    news: { icon: 'news', c: 4 },
  };
  const GROUPS: Array<{ key: 'all' | 'builtin' | 'community'; label: string }> = [
    { key: 'all', label: '全部' },
    { key: 'builtin', label: '内置' },
    { key: 'community', label: '社区' },
  ];

  let busyId = '';
  let managing = false;
  let query = '';
  let group: 'all' | 'builtin' | 'community' = 'all';

  let pages: Record<string, SchemaPage> = {};
  let pageBusy: Record<string, boolean> = {};
  let pageErrors: Record<string, string> = {};
  let frames: Record<string, number> = {};
  let actingKey = '';
  let active: { toolId: string; pageName: string } | null = null;

  $: visible = tools.filter((tool) => {
    if (group === 'builtin' && tool.source === 'community') return false;
    if (group === 'community' && tool.source !== 'community') return false;
    const key = query.trim().toLowerCase();
    if (!key) return true;
    return `${tool.name} ${tool.summary ?? ''} ${tool.id}`.toLowerCase().includes(key);
  });
  $: dashboard = visible.filter((tool) => tool.state === 'enabled');
  $: hiddenCount = visible.length - dashboard.length;
  $: enabledCount = tools.filter((tool) => tool.state === 'enabled').length;
  $: ensurePages(dashboard);
  $: activeTool = active ? tools.find((tool) => tool.id === active?.toolId) ?? null : null;
  $: if (activeTool && active?.pageName && shouldLoad(active.toolId, active.pageName)) {
    void loadPage(active.toolId, active.pageName);
  }

  function keyOf(toolId: string, pageName: string): string {
    return `${toolId}/${pageName}`;
  }

  function isBuiltin(tool: ToolRecord): boolean {
    return tool.source !== 'community';
  }

  function metaOf(tool: ToolRecord): { icon: string; c: number } {
    return TOOL_ICONS[tool.id.split('/').pop() ?? ''] ?? { icon: 'tools', c: 5 };
  }

  function stateLabel(tool: ToolRecord): string {
    return STATE_LABELS[tool.state] ?? tool.state;
  }

  function stateTone(tool: ToolRecord): string {
    if (tool.state === 'enabled') return 'brand';
    if (tool.state === 'failed' || tool.state === 'invalid') return 'red';
    return '';
  }

  function canToggle(tool: ToolRecord): boolean {
    return tool.state === 'enabled' || tool.state === 'disabled' || tool.state === 'failed';
  }

  function toggleHint(tool: ToolRecord): string {
    if (tool.state === 'invalid') return '清单无效，请先修复 tool.toml';
    if (tool.state === 'loaded' || tool.state === 'validated' || tool.state === 'discovered') return '启动流程进行中';
    return '';
  }

  function hasIframe(tool: ToolRecord): boolean {
    return (tool.capabilities?.ui ?? []).includes('iframe');
  }

  function panelKind(tool: ToolRecord): 'schema' | 'iframe' | 'none' {
    if ((tool.pages ?? []).length > 0) return 'schema';
    if (hasIframe(tool)) return 'iframe';
    return 'none';
  }

  function capabilities(tool: ToolRecord): string[] {
    const caps = tool.capabilities ?? {};
    const out: string[] = [];
    for (const kind of caps.data ?? []) out.push(`读取 ${kind}`);
    if ((caps.http ?? []).length) out.push(`联网 ${caps.http.length} 条规则`);
    for (const kind of caps.storage ?? []) out.push(`存储 ${kind}`);
    if (caps.jobs) out.push('定时任务');
    if (caps.notify) out.push('通知');
    if ((caps.ui ?? []).includes('page')) out.push('Schema 页面');
    if ((caps.ui ?? []).includes('iframe')) out.push('独立页面');
    return out;
  }

  function shouldLoad(toolId: string, pageName: string): boolean {
    const key = keyOf(toolId, pageName);
    return !demoMode && !pages[key] && !pageErrors[key] && !pageBusy[key];
  }

  function ensurePages(items: ToolRecord[]): void {
    for (const tool of items) {
      const entry = (tool.pages ?? [])[0];
      if (entry && shouldLoad(tool.id, entry.name)) void loadPage(tool.id, entry.name);
    }
  }

  async function loadPage(toolId: string, pageName: string): Promise<void> {
    const key = keyOf(toolId, pageName);
    pageBusy = { ...pageBusy, [key]: true };
    pageErrors = { ...pageErrors, [key]: '' };
    try {
      const schema = await api.toolPage(toolId, pageName);
      pages = { ...pages, [key]: schema };
    } catch (err) {
      pageErrors = { ...pageErrors, [key]: messageOf(err) };
    } finally {
      pageBusy = { ...pageBusy, [key]: false };
    }
  }

  async function act(
    toolId: string,
    pageName: string,
    action: string,
    payload: Record<string, unknown> | null,
  ): Promise<void> {
    if (actingKey) return;
    const key = keyOf(toolId, pageName);
    actingKey = key;
    try {
      const outcome = (await api.toolAction(toolId, action, payload)).result ?? {};
      if (outcome.message) onNotify(outcome.message);
      else if (!outcome.reload) onNotify('动作已执行');
      if (outcome.reload) {
        invalidate(key);
        await loadPage(toolId, pageName);
      }
    } catch (err) {
      onNotify(`动作失败：${messageOf(err)}`);
    } finally {
      actingKey = '';
    }
  }

  function invalidate(key: string): void {
    const next = { ...pages };
    delete next[key];
    pages = next;
  }

  function refresh(toolId: string, pageName?: string): void {
    if (demoMode) {
      onNotify('演示模式不读取工具页面');
      return;
    }
    if (!pageName) {
      frames = { ...frames, [toolId]: (frames[toolId] ?? 0) + 1 };
      return;
    }
    invalidate(keyOf(toolId, pageName));
    void loadPage(toolId, pageName);
  }

  function invalidateTool(toolId: string): void {
    const prefix = `${toolId}/`;
    const prune = <T>(map: Record<string, T>): Record<string, T> => {
      const next: Record<string, T> = {};
      for (const key of Object.keys(map)) {
        if (!key.startsWith(prefix)) next[key] = map[key];
      }
      return next;
    };
    pages = prune(pages);
    pageBusy = prune(pageBusy);
    pageErrors = prune(pageErrors);
  }

  async function toggle(tool: ToolRecord): Promise<void> {
    if (busyId) return;
    if (demoMode) {
      onNotify('演示模式不修改工具状态');
      return;
    }
    if (!canToggle(tool)) {
      onNotify(toggleHint(tool) || `当前状态（${stateLabel(tool)}）不可切换`);
      return;
    }
    const disabling = tool.state === 'enabled';
    busyId = tool.id;
    try {
      if (disabling) await api.disableTool(tool.id);
      else await api.enableTool(tool.id);
      invalidateTool(tool.id);
      await onReload();
      onNotify(`${tool.name}已${disabling ? '停用' : '启用'}`);
    } catch (err) {
      onNotify(`${disabling ? '停用' : '启用'}失败：${messageOf(err)}`);
    } finally {
      busyId = '';
    }
  }

  function launch(tool: ToolRecord, pageName?: string): void {
    if (demoMode) {
      onNotify('演示模式不读取工具页面');
      return;
    }
    if (tool.state !== 'enabled') {
      onNotify(`${tool.name}${stateLabel(tool)}，请先在「管理」中启用`);
      return;
    }
    const entry = pageName
      ? (tool.pages ?? []).find((item) => item.name === pageName) ?? null
      : (tool.pages ?? [])[0] ?? null;
    if (entry) {
      active = { toolId: tool.id, pageName: entry.name };
      return;
    }
    if (hasIframe(tool)) {
      active = { toolId: tool.id, pageName: '' };
      return;
    }
    onNotify('该工具没有可展示的页面');
  }

  function back(): void {
    active = null;
  }

  function refreshActive(): void {
    if (!active) return;
    refresh(active.toolId, active.pageName || undefined);
  }

  function onKeydown(event: KeyboardEvent): void {
    if (event.key === 'Escape' && active) back();
  }

  function iframeUrl(tool: ToolRecord): string {
    return `/tools/${tool.id.split('/').map(encodeURIComponent).join('/')}/`;
  }
</script>

<svelte:window on:keydown={onKeydown} />

<section class="page is-active">
  {#if active && activeTool}
    {@const pageName = active.pageName}
    {@const key = pageName ? keyOf(activeTool.id, pageName) : ''}
    <div class="tool-workspace-bar">
      <button class="btn sm ghost" on:click={back}><Icon name="chevron-l" small />返回工具箱</button>
      <div class="tool-workspace-title">
        <b>{activeTool.name}</b>
        <small>{pageName ? 'Schema 渲染' : '独立页面 · 不透明源沙箱'} · {activeTool.id}</small>
      </div>
      <button class="btn sm ghost" disabled={!!actingKey || pageBusy[key]} on:click={refreshActive}>
        <Icon name="refresh" small />刷新
      </button>
    </div>

    {#if pageName}
      {#if pageBusy[key] && !pages[key]}
        <p class="sch-empty">正在读取页面…</p>
      {:else if pageErrors[key]}
        <div class="sch-error-box">
          <b>页面读取失败</b>
          <span>{pageErrors[key]}</span>
          <button class="btn sm" on:click={() => refresh(activeTool.id, pageName)}>重试</button>
        </div>
      {:else if pages[key]}
        <div class="tool-page-body">
          <SchemaView
            blocks={pages[key].blocks}
            onAct={(action, payload) => act(activeTool.id, pageName, action, payload)}
            busy={actingKey === key || pageBusy[key]}
          />
        </div>
      {/if}
    {:else}
      {#key frames[activeTool.id] ?? 0}
        <iframe
          class="tool-page-frame"
          src={iframeUrl(activeTool)}
          title={activeTool.name}
          sandbox="allow-scripts allow-forms allow-modals allow-downloads allow-popups"
          referrerpolicy="no-referrer"
        ></iframe>
      {/key}
    {/if}
  {:else}
    <div class="page-head">
      <div>
        <p class="eyebrow">平台</p>
        <h1>工具箱</h1>
        <p class="sub">{enabledCount} 个界面已加载 · {tools.length} 个已发现 · 每个工具的界面由工具自己提供</p>
      </div>
      <div class="head-actions">
        <button class="btn sm" class:primary={managing} on:click={() => (managing = !managing)}>
          <Icon name={managing ? 'check' : 'settings'} small />{managing ? '完成' : '管理'}
        </button>
      </div>
    </div>

    {#if managing}
      <div class="manage-actions">
        <button class="btn sm" disabled title="安装器将在 P2 开放">安装工具</button>
      </div>
      <p class="section-label">已发现工具 <span class="hint">内置随宿主分发 · 社区工具需在清单中声明能力</span></p>
      {#if tools.length === 0}
        <div class="card sch-empty">未读取到工具。请确认本机服务已装配工具运行时。</div>
      {:else}
        <div class="tool-grid">
          {#each tools as tool (tool.id)}
            {@const meta = metaOf(tool)}
            <article class="tool-card">
              <div class="tool-top">
                <span class={`tool-icon c${meta.c}`}><Icon name={meta.icon} /></span>
                <div class="tool-title">
                  <h3>{tool.name}<span class="chip">{isBuiltin(tool) ? '内置' : '社区'}</span></h3>
                  <p>{tool.id} · v{tool.version || '0.0.0'} · API {tool.api ?? 0}</p>
                </div>
                <button
                  class="switch"
                  role="switch"
                  aria-checked={tool.state === 'enabled'}
                  aria-label={`启用 ${tool.name}`}
                  disabled={busyId === tool.id || !canToggle(tool)}
                  title={toggleHint(tool)}
                  on:click={() => toggle(tool)}
                ></button>
              </div>
              <p class="tool-desc">{tool.summary || '没有摘要。'}</p>
              {#if tool.error}<p class="tool-error"><Icon name="shield" small />{tool.error}</p>{/if}
              <div class="perm-row">
                <span class={`chip ${stateTone(tool)}`}>{stateLabel(tool)}</span>
                {#if (tool.faults ?? 0) > 0}<span class="chip amber">故障 {tool.faults} 次</span>{/if}
                {#each capabilities(tool) as cap}<span class="perm"><Icon name="shield" small />{cap}</span>{/each}
              </div>
              <div class="tool-foot">
                <span class="status" class:off={tool.state !== 'enabled'} class:bad={tool.state === 'failed' || tool.state === 'invalid'}>
                  <span class="dot"></span>{stateLabel(tool)}
                </span>
                <div class="row-actions">
                  {#each tool.pages ?? [] as entry (entry.name)}
                    <button class="btn sm" disabled={tool.state !== 'enabled'} on:click={() => launch(tool, entry.name)}>{entry.title}</button>
                  {/each}
                  {#if hasIframe(tool)}
                    <button class="btn sm ghost" disabled={tool.state !== 'enabled'} on:click={() => launch(tool)}>独立页面</button>
                  {/if}
                  {#if (tool.pages ?? []).length === 0 && !hasIframe(tool)}
                    <span class="hint">无页面</span>
                  {/if}
                </div>
              </div>
            </article>
          {/each}
        </div>
      {/if}
      <div class="note-card">
        <Icon name="shield" />
        <span>工具只能看到清单里声明过的能力，凭据（L2）不会进入工具上下文；每次联网与数据读取都会写入审计日志。插件与主程序同进程运行，没有沙箱，分享前请阅读源码。当前已装配 {status?.tools ?? tools.length} 个工具。</span>
      </div>
    {:else}
      <div class="toolbox-toolbar">
        <label class="tool-search">
          <Icon name="search" small />
          <input type="search" bind:value={query} placeholder="搜索工具" autocomplete="off" />
        </label>
        <div class="toolbox-chips" role="group" aria-label="工具来源">
          {#each GROUPS as entry (entry.key)}
            <button class="chip-btn" aria-pressed={group === entry.key} on:click={() => (group = entry.key)}>{entry.label}</button>
          {/each}
        </div>
      </div>
      {#if dashboard.length === 0}
        <div class="card sch-empty">没有匹配的已启用工具。</div>
      {:else}
        <div class="tool-panels">
          {#each dashboard as tool (tool.id)}
            {@const meta = metaOf(tool)}
            {@const kind = panelKind(tool)}
            {@const entry = kind === 'schema' ? (tool.pages ?? [])[0] : null}
            {@const key = entry ? keyOf(tool.id, entry.name) : ''}
            <article class="tool-panel" class:wide={kind === 'iframe'}>
              <header class="tool-panel-head">
                <span class={`tool-icon c${meta.c}`}><Icon name={meta.icon} /></span>
                <div class="tool-panel-name">
                  <b>{tool.name}</b>
                  <small>{isBuiltin(tool) ? '内置' : '社区'} · {tool.id}</small>
                </div>
                {#if kind === 'iframe'}
                  <button class="btn sm ghost" title="刷新界面" on:click={() => refresh(tool.id)}><Icon name="refresh" small /></button>
                {:else if kind === 'schema'}
                  <button class="btn sm ghost" title="刷新界面" on:click={() => refresh(tool.id, entry?.name)}><Icon name="refresh" small /></button>
                {/if}
                {#if kind !== 'none'}
                  <button class="btn sm ghost" title="展开工作区" on:click={() => launch(tool)}><Icon name="external" small />展开</button>
                {/if}
              </header>
              <div class="tool-panel-body">
                {#if demoMode}
                  <p class="tool-panel-note">{tool.summary || '演示模式不读取工具页面。'}</p>
                {:else if kind === 'iframe'}
                  {#key frames[tool.id] ?? 0}
                    <iframe
                      class="tool-panel-frame"
                      src={iframeUrl(tool)}
                      title={tool.name}
                      sandbox="allow-scripts allow-forms allow-modals allow-downloads allow-popups"
                      referrerpolicy="no-referrer"
                    ></iframe>
                  {/key}
                {:else if kind === 'none'}
                  <p class="tool-panel-note">该工具没有可展示的页面。</p>
                {:else if pageBusy[key] && !pages[key]}
                  <p class="tool-panel-note">正在读取界面…</p>
                {:else if pageErrors[key]}
                  <div class="tool-panel-error">
                    <span>{pageErrors[key]}</span>
                    <button class="btn sm" on:click={() => refresh(tool.id, entry?.name)}>重试</button>
                  </div>
                {:else if pages[key]}
                  <div class="tool-panel-schema">
                    <SchemaView
                      blocks={pages[key].blocks}
                      onAct={(action, payload) => act(tool.id, entry?.name ?? '', action, payload)}
                      busy={actingKey === key}
                    />
                  </div>
                {/if}
              </div>
            </article>
          {/each}
        </div>
      {/if}
      {#if hiddenCount > 0}
        <p class="tool-panel-more">{hiddenCount} 个工具未启用<button class="btn sm ghost" on:click={() => (managing = true)}>去启用</button></p>
      {/if}
    {/if}
  {/if}
</section>
