<script lang="ts">
  import Icon from '../components/Icon.svelte';
  import type { ToolRecord } from '../lib/api';

  export let tools: ToolRecord[] = [];
  export let demoMode = false;
  export let onGo: (page: string) => void = () => {};
  export let onReload: () => Promise<void> = async () => {};

  const TOOL_ID = 'pzhutools/toolbox';

  let frame = 0;
  let loaded = false;
  let checking = false;

  $: tool = tools.find((item) => item.id === TOOL_ID) ?? null;
  $: enabled = tool?.state === 'enabled';
  $: hasIframe = (tool?.capabilities?.ui ?? []).includes('iframe');
  $: canEmbed = !demoMode && enabled && hasIframe;
  $: frameSrc = `/tools/${TOOL_ID.split('/').map(encodeURIComponent).join('/')}/`;

  function stateLabel(item: ToolRecord): string {
    if (item.state === 'disabled') return '已停用';
    if (item.state === 'failed') return '加载失败';
    if (item.state === 'invalid') return '清单无效';
    return item.state === 'enabled' ? '已启用' : '启动中';
  }

  function stateHint(item: ToolRecord): string {
    if (item.state === 'disabled') return '工具停用后不会提供页面，侧边栏入口也已隐藏。到工具箱打开开关，再回到这里即可使用。';
    if (item.state === 'failed' || item.state === 'invalid') {
      return '工具当前无法加载，侧边栏入口已隐藏。到工具箱查看错误详情，修复或联系作者后再试。';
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
      <p class="eyebrow">社区插件 · 浏览器本地转换</p>
      <h1>格式转换</h1>
      <p class="sub">
        {#if demoMode}
          演示模式不加载社区工具页面。
        {:else if tool}
          {tool.summary || 'Word / Excel / HTML / TXT 与 Markdown 互转。'}
        {:else}
          宿主还没有发现「格式转换」社区工具。
        {/if}
      </p>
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
    <div class="card convert-empty">
      <span class="convert-empty-icon"><Icon name="convert" /></span>
      <b>演示模式不加载工具页面</b>
      <p>真实环境下，这里会嵌入已启用的「格式转换」社区插件；所有文件都留在本机浏览器内。</p>
      <div class="convert-empty-actions">
        <button class="btn sm" on:click={() => onGo('tools')}>打开工具箱</button>
      </div>
    </div>
  {:else if !tool}
    <div class="card convert-empty">
      <span class="convert-empty-icon"><Icon name="convert" /></span>
      <b>没有发现「格式转换」</b>
      <p>这个社区插件还没有安装，或宿主没有扫描到。安装并启用后，本页会直接出现工具界面。</p>
      <div class="convert-empty-actions">
        <button class="btn sm primary" on:click={() => onGo('tools')}>打开工具箱</button>
        <button class="btn sm" disabled={checking} on:click={recheck}>{checking ? '正在检测…' : '重新检测'}</button>
      </div>
    </div>
  {:else if !enabled}
    <div class="card convert-empty">
      <span class="convert-empty-icon"><Icon name="convert" /></span>
      <b>「格式转换」{stateLabel(tool)}</b>
      <p>{stateHint(tool)}</p>
      {#if tool.error}<p class="convert-error">{tool.error}</p>{/if}
      <div class="convert-empty-actions">
        <button class="btn sm primary" on:click={() => onGo('tools')}>去工具箱启用</button>
        <button class="btn sm" disabled={checking} on:click={recheck}>{checking ? '正在检测…' : '重新检测'}</button>
      </div>
    </div>
  {:else if !hasIframe}
    <div class="card convert-empty">
      <span class="convert-empty-icon"><Icon name="convert" /></span>
      <b>工具没有声明独立页面</b>
      <p>「格式转换」已启用，但清单没有声明 <code>ui = ["iframe"]</code>，宿主无法在这里承载它的页面。</p>
      <div class="convert-empty-actions">
        <button class="btn sm" on:click={() => onGo('tools')}>去工具箱查看</button>
      </div>
    </div>
  {:else}
    <div class="convert-meta">
      <span class="status"><span class="dot"></span>{tool.name} · v{tool.version || '0.0.0'}</span>
      <span class="hint">页面由工具自带 · 沙箱隔离，读不到宿主登录态与数据</span>
    </div>
    <div class="convert-frame">
      {#if !loaded}
        <div class="convert-loading" role="status"><span class="convert-spinner"></span>正在加载工具页面…</div>
      {/if}
      {#key frame}
        <iframe
          src={frameSrc}
          title="格式转换"
          sandbox="allow-scripts allow-forms allow-modals allow-downloads allow-popups"
          referrerpolicy="no-referrer"
          on:load={() => (loaded = true)}
        ></iframe>
      {/key}
    </div>
    <p class="convert-note"><Icon name="shield" small />转换在浏览器内完成，文件不会上传；页面运行在不透明源沙箱中。</p>
  {/if}
</section>
