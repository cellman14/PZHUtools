<script lang="ts">
  import Icon from '../components/Icon.svelte';
  import type { ToolRecord } from '../lib/api';

  export let toolId = '';
  export let tools: ToolRecord[] = [];
  export let demoMode = false;
  export let onGo: (page: string) => void = () => {};
  export let onReload: () => Promise<void> = async () => {};

  let frame = 0;
  let loaded = false;
  let checking = false;

  $: tool = tools.find((item) => item.id === toolId) ?? null;
  $: presentation = tool?.presentation ?? null;
  $: enabled = tool?.state === 'enabled';
  $: hasIframe = (tool?.capabilities?.ui ?? []).includes('iframe');
  $: canEmbed = !demoMode && enabled && hasIframe && !!presentation;
  $: frameSrc = `/tools/${toolId.split('/').map(encodeURIComponent).join('/')}/`;

  function stateLabel(item: ToolRecord): string {
    if (item.state === 'disabled') return '已停用';
    if (item.state === 'failed') return '加载失败';
    if (item.state === 'invalid') return '清单无效';
    return item.state === 'enabled' ? '已启用' : '启动中';
  }

  function stateHint(item: ToolRecord): string {
    if (item.state === 'disabled') return '工具停用后不会提供页面。到工具箱打开开关，再回到这里即可使用。';
    if (item.state === 'failed' || item.state === 'invalid') {
      return '工具当前无法加载。到工具箱查看错误详情，修复或联系作者后再试。';
    }
    return '工具正在启动或切换状态，稍等片刻再刷新。';
  }

  function reloadFrame(): void {
    if (!canEmbed) return;
    loaded = false;
    frame += 1;
  }

  async function recheck(): Promise<void> {
    if (checking) return;
    checking = true;
    loaded = false;
    try {
      await onReload();
    } finally {
      checking = false;
    }
  }
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">{presentation?.group ?? '工具'} · 独立页面</p>
      <h1>{presentation?.label ?? tool?.name ?? '工具页面'}</h1>
      <p class="sub">{tool?.summary ?? `工具 ${toolId} 的独立页面`}</p>
    </div>
    <div class="head-actions">
      {#if tool}
        <span class={`chip ${enabled ? 'brand' : tool.state === 'failed' || tool.state === 'invalid' ? 'red' : 'quiet'}`}>
          {stateLabel(tool)}
        </span>
      {/if}
      <button class="btn sm ghost" on:click={() => onGo('tools')}><Icon name="tools" small />工具箱</button>
      {#if canEmbed}
        <button class="btn sm" on:click={reloadFrame}><Icon name="refresh" small />刷新</button>
      {/if}
    </div>
  </div>

  {#if demoMode}
    <div class="card embed-empty">
      <span class="embed-empty-icon"><Icon name={presentation?.icon ?? 'tools'} /></span>
      <b>演示模式不加载工具页面</b>
      <p>此页面由工具自带，并在沙箱 iframe 中运行；演示数据不会连接工具运行时。</p>
    </div>
  {:else if !tool}
    <div class="card embed-empty">
      <span class="embed-empty-icon"><Icon name="tools" /></span>
      <b>工具未安装或宿主尚未发现</b>
      <p>工具标识：{toolId}。安装并启用后，宿主会在这里显示它声明的独立页面。</p>
      <div class="embed-empty-actions">
        <button class="btn sm primary" on:click={() => onGo('tools')}>打开工具箱</button>
        <button class="btn sm" disabled={checking} on:click={recheck}>{checking ? '正在检测…' : '重新检测'}</button>
      </div>
    </div>
  {:else if !enabled}
    <div class="card embed-empty">
      <span class="embed-empty-icon"><Icon name={presentation?.icon ?? 'tools'} /></span>
      <b>{presentation?.label ?? tool.name} · {stateLabel(tool)}</b>
      <p>{stateHint(tool)}</p>
      {#if tool.error}<p class="embed-error">{tool.error}</p>{/if}
      <div class="embed-empty-actions">
        <button class="btn sm primary" on:click={() => onGo('tools')}>去工具箱启用</button>
        <button class="btn sm" disabled={checking} on:click={recheck}>{checking ? '正在检测…' : '重新检测'}</button>
      </div>
    </div>
  {:else if !hasIframe || !presentation}
    <div class="card embed-empty">
      <span class="embed-empty-icon"><Icon name="tools" /></span>
      <b>工具没有声明可用的独立入口</b>
      <p>工具需要声明 <code>ui = ["iframe"]</code> 和顶层 <code>[presentation]</code> 元数据。</p>
      <div class="embed-empty-actions"><button class="btn sm" on:click={() => onGo('tools')}>去工具箱查看</button></div>
    </div>
  {:else}
    <div class="embed-meta">
      <span class="status"><span class="dot"></span>{tool.name} · v{tool.version || '0.0.0'}</span>
      <span class="hint">页面由工具自带 · 沙箱隔离，读不到宿主登录态与数据</span>
    </div>
    <div class="embed-frame">
      {#if !loaded}
        <div class="embed-loading" role="status"><span class="embed-spinner"></span>正在加载工具页面…</div>
      {/if}
      {#key frame}
        <iframe
          src={frameSrc}
          title={presentation.label}
          sandbox="allow-scripts allow-forms allow-modals allow-downloads allow-popups"
          referrerpolicy="no-referrer"
          on:load={() => (loaded = true)}
        ></iframe>
      {/key}
    </div>
    <p class="embed-note"><Icon name="shield" small />工具页面运行在不透明源沙箱中，不能读取宿主 API、Cookie 或存储。</p>
  {/if}
</section>
