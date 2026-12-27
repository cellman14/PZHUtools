<script lang="ts">
  import Icon from '../components/Icon.svelte';
  import { api, messageOf, type Status, type ToolRecord } from '../lib/api';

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
    grades: { icon: 'score', c: 1 },
    countdown: { icon: 'clock', c: 1 },
  };
  const GROUPS: Array<{ key: 'all' | 'builtin' | 'community'; label: string }> = [
    { key: 'all', label: '全部' },
    { key: 'builtin', label: '内置' },
    { key: 'community', label: '社区' },
  ];

  let busyId = '';
  let query = '';
  let group: 'all' | 'builtin' | 'community' = 'all';

  $: visible = tools.filter((tool) => {
    if (group === 'builtin' && tool.source === 'community') return false;
    if (group === 'community' && tool.source !== 'community') return false;
    const key = query.trim().toLowerCase();
    if (!key) return true;
    return `${tool.name} ${tool.summary ?? ''} ${tool.id}`.toLowerCase().includes(key);
  });
  $: enabledCount = tools.filter((tool) => tool.state === 'enabled').length;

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

  function capabilities(tool: ToolRecord): string[] {
    const caps = tool.capabilities ?? {};
    const out: string[] = [];
    for (const kind of caps.data ?? []) out.push(`读取 ${kind}`);
    if ((caps.http ?? []).length) out.push(`联网 ${caps.http.length} 条规则`);
    for (const kind of caps.storage ?? []) out.push(`存储 ${kind}`);
    if (caps.jobs) out.push('定时任务');
    if (caps.notify) out.push('通知');
    if ((caps.ui ?? []).includes('page')) out.push('Schema 页面');
    if ((caps.ui ?? []).includes('card')) out.push('首页卡片');
    if ((caps.ui ?? []).includes('iframe')) out.push('独立页面');
    return out;
  }

  function surfaceHint(tool: ToolRecord): string {
    if (tool.state !== 'enabled') return '';
    const label = tool.presentation?.label;
    if (label) return `入口在侧边栏「${label}」`;
    return (tool.pages ?? []).some((entry) => entry.name === 'card') ? '显示在「今日」' : '';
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
      await onReload();
      onNotify(`${tool.name}已${disabling ? '停用' : '启用'}`);
    } catch (err) {
      onNotify(`${disabling ? '停用' : '启用'}失败：${messageOf(err)}`);
    } finally {
      busyId = '';
    }
  }
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">平台</p>
      <h1>工具箱</h1>
      <p class="sub">{enabledCount} 个已启用 · {tools.length} 个已发现 · 开关决定工具是否在宿主中生效</p>
    </div>
    <div class="head-actions">
      <button class="btn sm" disabled title="安装器将在 P2 开放">安装工具</button>
    </div>
  </div>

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

  {#if visible.length === 0}
    <div class="card sch-empty">没有匹配的工具。</div>
  {:else}
    <p class="section-label">全部工具 <span class="hint">内置随宿主分发 · 社区工具需在清单中声明能力</span></p>
    <div class="tool-grid">
      {#each visible as tool (tool.id)}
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
            {#if surfaceHint(tool)}<span class="hint">{surfaceHint(tool)}</span>{/if}
          </div>
        </article>
      {/each}
    </div>
  {/if}

  <div class="note-card">
    <Icon name="shield" />
    <span>工具只能看到清单里声明过的能力，凭据（L2）不会进入工具上下文；每次联网与数据读取都会写入审计日志。开关只控制工具是否生效，展示位置由宿主统一安排——声明首页卡片的工具会出现在「今日」。当前已装配 {status?.tools ?? tools.length} 个工具。</span>
  </div>
</section>
