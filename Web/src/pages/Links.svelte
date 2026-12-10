<script lang="ts">
  import Icon from '../components/Icon.svelte';
  import SchemaView from '../components/SchemaView.svelte';
  import { api, messageOf, type SchemaPage, type ToolRecord } from '../lib/api';

  export let tools: ToolRecord[] = [];
  export let onGo: (page: string) => void = () => {};
  export let onNotify: (text: string) => void = () => {};

  const TOOL_ID = 'pzhutools/links';

  let selected = '';
  let schema: SchemaPage | null = null;
  let busy = false;
  let error = '';
  let request = 0;
  let loadedKey = '';

  $: tool = tools.find((item) => item.id === TOOL_ID && item.state === 'enabled') ?? null;
  $: pages = (tool?.pages ?? []).filter((page) => page.name !== 'card');

  $: if (!tool) {
    schema = null;
    error = '';
    selected = '';
    loadedKey = '';
  } else if (pages.length > 0 && !pages.some((page) => page.name === selected)) {
    selected = pages[0].name;
  }

  $: if (tool && selected) {
    const key = `${tool.id}/${selected}`;
    if (key !== loadedKey) {
      loadedKey = key;
      void loadPage(tool.id, selected);
    }
  }

  async function loadPage(toolId: string, name: string): Promise<void> {
    const id = ++request;
    busy = true;
    error = '';
    try {
      const page = await api.toolPage(toolId, name);
      if (id !== request) return;
      schema = page;
    } catch (err) {
      if (id !== request) return;
      schema = null;
      error = messageOf(err);
    } finally {
      if (id === request) busy = false;
    }
  }

  function retry(): void {
    if (!tool || !selected) return;
    void loadPage(tool.id, selected);
  }

  async function act(action: string, payload: Record<string, unknown> | null): Promise<void> {
    if (!tool) return;
    const id = ++request;
    busy = true;
    try {
      const result = await api.toolAction(tool.id, action, payload);
      const outcome = result.result;
      if (outcome?.message) onNotify(outcome.message);
      if (outcome?.reload && selected) {
        const page = await api.toolPage(tool.id, selected);
        if (id === request) schema = page;
      }
    } catch (err) {
      if (id === request) onNotify(`操作失败：${messageOf(err)}`);
    } finally {
      if (id === request) busy = false;
    }
  }
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">校内公开入口 · 只读导航</p>
      <h1>校内导航</h1>
      <p class="sub">
        {#if tool}
          {pages.length} 个分类 · 点击名称在新标签页打开 · 自定义入口保存在本工具存储
        {:else}
          工具未启用 · 启用后可浏览与自定义校内入口
        {/if}
      </p>
    </div>
    <div class="head-actions">
      <button class="btn sm" disabled={busy || !tool} on:click={retry}>
        <Icon name="refresh" small />刷新
      </button>
    </div>
  </div>

  {#if !tool}
    <div class="card links-empty">
      <p>「校内导航」工具没有启用。</p>
      <button class="btn sm" on:click={() => onGo('tools')}>去工具箱启用</button>
    </div>
  {:else if pages.length === 0}
    <div class="card links-empty">工具没有注册可显示的页面。</div>
  {:else}
    <div class="links-tabs" role="group" aria-label="导航分类">
      {#each pages as page (page.name)}
        <button
          class="chip-btn"
          aria-pressed={selected === page.name}
          on:click={() => (selected = page.name)}
        >{page.title}</button>
      {/each}
    </div>

    {#if error}
      <div class="card links-empty">
        <p>页面加载失败：{error}</p>
        <button class="btn sm" on:click={retry}>重试</button>
      </div>
    {:else if schema}
      <div class="card links-panel">
        <SchemaView blocks={schema.blocks} {busy} onAct={act} />
      </div>
    {:else}
      <div class="card links-empty">正在加载…</div>
    {/if}
  {/if}
</section>

<style>
  .links-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
  .links-panel { padding: 18px; display: grid; gap: 14px; }
  .links-empty {
    padding: 32px 18px; display: grid; justify-items: center; gap: 12px;
    color: var(--ink-3); font-size: 13px; text-align: center;
  }
</style>
