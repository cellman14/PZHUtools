<script lang="ts">
  import Icon from '../components/Icon.svelte';
  import SchemaView from '../components/SchemaView.svelte';
  import { api, messageOf, waitRefreshDone, type SchemaPage, type ToolRecord } from '../lib/api';

  export let tools: ToolRecord[] = [];
  export let onGo: (page: string) => void = () => {};
  export let onNotify: (text: string) => void = () => {};

  const TOOL_ID = 'pzhutools/grades';

  let schema: SchemaPage | null = null;
  let busy = false;
  let refreshing = false;
  let error = '';
  let request = 0;
  let loaded = false;

  $: tool = tools.find((item) => item.id === TOOL_ID && item.state === 'enabled') ?? null;

  $: if (!tool) {
    schema = null;
    error = '';
    loaded = false;
    request += 1;
  } else if (!loaded) {
    loaded = true;
    void loadPage();
  }

  async function loadPage(): Promise<void> {
    const id = ++request;
    busy = true;
    error = '';
    try {
      if (tool) {
        try {
          await api.toolAction(TOOL_ID, 'check-grades');
          window.dispatchEvent(new Event('pz-notifications'));
        } catch (err) {
          // 新成绩检测失败不阻塞页面刷新
        }
      }
      const page = await api.toolPage(TOOL_ID, 'index');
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

  async function act(action: string, payload: Record<string, unknown> | null): Promise<void> {
    const id = ++request;
    busy = true;
    try {
      const result = await api.toolAction(TOOL_ID, action, payload);
      const outcome = result.result;
      if (outcome?.message) onNotify(outcome.message);
      if (outcome?.reload) {
        const page = await api.toolPage(TOOL_ID, 'index');
        if (id === request) schema = page;
      }
    } catch (err) {
      if (id === request) onNotify(`操作失败：${messageOf(err)}`);
    } finally {
      if (id === request) busy = false;
    }
  }

  async function refresh(): Promise<void> {
    if (refreshing) return;
    refreshing = true;
    try {
      const result = await api.refreshData(['grades'], true);
      if (!result.started) {
        onNotify(result.reason ?? '刚刚刷新过，稍后再试');
        return;
      }
      onNotify('已开始后台刷新成绩，完成后自动更新');
      waitRefreshDone(['grades'], () => { void loadPage(); });
    } catch (err) {
      onNotify(`刷新失败：${messageOf(err)}`);
    } finally {
      refreshing = false;
    }
  }
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">教务系统 · 只读</p>
      <h1>成绩查询</h1>
      <p class="sub">
        {#if tool}
          按学期查看课程成绩、学分与加权绩点 · 数据保存在本机快照
        {:else}
          工具未启用 · 启用后可查看教务系统成绩
        {/if}
      </p>
    </div>
    <div class="head-actions">
      <button class="btn sm" disabled={busy || refreshing || !tool} on:click={refresh}>
        <Icon name="refresh" small />{refreshing ? '刷新中' : '刷新成绩'}
      </button>
    </div>
  </div>

  {#if !tool}
    <div class="card links-empty">
      <p>「成绩查询」工具没有启用。</p>
      <button class="btn sm" on:click={() => onGo('tools')}>去工具箱启用</button>
    </div>
  {:else if error}
    <div class="card links-empty">
      <p>页面加载失败：{error}</p>
      <button class="btn sm" on:click={loadPage}>重试</button>
    </div>
  {:else if schema}
    <div class="card links-panel">
      <SchemaView blocks={schema.blocks} {busy} onAct={act} />
    </div>
  {:else}
    <div class="card links-empty">正在加载…</div>
  {/if}
</section>

<style>
  .links-panel { padding: 18px; display: grid; gap: 14px; }
  .links-empty {
    padding: 32px 18px; display: grid; justify-items: center; gap: 12px;
    color: var(--ink-3); font-size: 13px; text-align: center;
  }
</style>
