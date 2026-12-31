<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import {
    api, ApiFailure, messageOf, waitRefreshDone,
    type AccountStatus, type AuditEntry, type AuthResult, type DeviceInfo, type Health,
    type PairCode, type ProviderInfo, type Settings, type Status,
  } from '../lib/api';
  import { formatMoment, formatStamp } from '../lib/format';
  import { THEME_PACKS } from '../lib/theme';

  export let mode: 'system' | 'light' | 'dark' = 'system';
  export let pack = 'cornflower';
  export let status: Status | null = null;
  export let onMode: (value: 'system' | 'light' | 'dark') => void = () => {};
  export let onPack: (id: string) => void = () => {};
  export let onNotify: (text: string) => void = () => {};
  export let onRefresh: () => Promise<void> = async () => {};
  export let onNotifications: (enabled: boolean) => void = () => {};

  const STATE_LABELS: Record<AccountStatus, string> = {
    logged_in: '已登录', expired: '登录已失效', missing: '未登录',
  };
  const AUTH_LABELS: Record<string, string> = { cookies: 'Cookie 凭据', token: 'Token 凭据' };
  const METHODS: Record<string, { qr?: boolean; password?: boolean; refresh?: boolean }> = {
    chaoxing: { qr: true, password: true },
    jwci: { password: true },
    zx: { qr: true, refresh: true },
  };

  let settings: Settings | null = null;
  let health: Health | null = null;
  let accountsOpen = false;
  let showThemes = false;
  let portValue = 8768;
  let portSaving = false;
  let dataBusy = '';

  let audit: AuditEntry[] = [];
  let auditOpen = false;
  let auditLoading = false;

  let devices: DeviceInfo[] = [];
  let devicesLoading = false;
  let pair: PairCode | null = null;
  let pairLeft = 0;
  let pairBusy = false;

  let login: { provider: string; label: string; method: 'qr' | 'password' } | null = null;
  let loginCard: HTMLDivElement | null = null;
  let qr: { png: string; token: string; message: string; state: 'waiting' | 'error' } | null = null;
  let qrBusy = false;
  let pollBusy = false;
  let authUser = '';
  let authPass = '';
  let busy = false;
  let refreshing = '';
  let formError = '';

  let pairTimer: number | null = null;
  let qrTimer: number | null = null;

  $: providers = status?.providers ?? [];
  $: accounts = status?.accounts ?? {};
  $: accountSummary = providers.length === 0
    ? '未读取到账号来源'
    : providers.map((provider) => `${provider.label} ${STATE_LABELS[accounts[provider.id] ?? 'missing']}`).join(' · ');
  $: if (login && loginCard) loginCard.focus();

  function stateOf(id: string): AccountStatus {
    return accounts[id] ?? 'missing';
  }

  function closeAccounts(): void {
    if (login) closeLogin();
    accountsOpen = false;
  }

  function auditTime(value: string): string {
    const at = new Date(value.includes('T') ? value : `${value.replace(' ', 'T')}Z`);
    return Number.isNaN(at.getTime()) ? value : formatMoment(at);
  }

  async function loadRemote(): Promise<void> {
    const [settingsRes, healthRes, devicesRes] = await Promise.allSettled([
      api.settings(), api.health(), api.devices(),
    ]);
    if (settingsRes.status === 'fulfilled') {
      settings = settingsRes.value;
      portValue = settings.port;
    }
    if (healthRes.status === 'fulfilled') health = healthRes.value;
    if (devicesRes.status === 'fulfilled') devices = devicesRes.value;
  }

  async function saveSettings(patch: Partial<Settings>, label: string): Promise<boolean> {
    try {
      await api.saveSettings(patch);
      onNotify(`${label}已保存`);
      return true;
    } catch (err) {
      onNotify(`保存失败：${messageOf(err)}`);
      try { settings = await api.settings(); } catch (e) { /* 保留现状 */ }
      return false;
    }
  }

  async function refreshDataset(target: string, label: string): Promise<void> {
    if (dataBusy) return;
    dataBusy = target;
    try {
      const result = await api.refreshData([target], true);
      if (!result.started) {
        onNotify(result.reason ?? '刷新任务未启动');
        return;
      }
      onNotify(`已开始刷新${label}，完成后自动更新`);
      waitRefreshDone([target], () => { void onRefresh(); });
    } catch (err) {
      onNotify(`刷新失败：${messageOf(err)}`);
    } finally {
      dataBusy = '';
    }
  }

  function toggleNotifications(): void {
    if (!settings) return;
    const next = !settings.notifications;
    settings = { ...settings, notifications: next };
    onNotifications(next);
    if (next && typeof Notification !== 'undefined' && Notification.permission === 'default') {
      void Promise.resolve(Notification.requestPermission()).catch(() => {});
    }
    void saveSettings({ notifications: next }, '通知设置').then((ok) => {
      if (!ok) onNotifications(settings?.notifications ?? !next);
    });
  }

  function toggleLan(): void {
    if (!settings) return;
    settings = { ...settings, lan_enabled: !settings.lan_enabled };
    if (!settings.lan_enabled) stopPair();
    void saveSettings({ lan_enabled: settings.lan_enabled }, '受信设备访问');
  }

  async function savePort(): Promise<void> {
    if (!settings || portSaving) return;
    if (!Number.isInteger(portValue) || portValue < 1 || portValue > 65535) {
      onNotify('端口需为 1–65535 的整数');
      return;
    }
    portSaving = true;
    try {
      await api.saveSettings({ port: portValue });
      settings = { ...settings, port: portValue };
      onNotify('端口已保存 · 重启本机服务后生效');
    } catch (err) {
      onNotify(`保存失败：${messageOf(err)}`);
    } finally {
      portSaving = false;
    }
  }

  async function loadAudit(): Promise<void> {
    auditLoading = true;
    try {
      audit = await api.audit(50);
    } catch (err) {
      onNotify(`审计读取失败：${messageOf(err)}`);
    } finally {
      auditLoading = false;
    }
  }

  async function toggleAudit(): Promise<void> {
    auditOpen = !auditOpen;
    if (auditOpen) await loadAudit();
  }

  function stopPair(): void {
    if (pairTimer !== null) {
      window.clearInterval(pairTimer);
      pairTimer = null;
    }
    pair = null;
    pairLeft = 0;
  }

  async function startPair(): Promise<void> {
    if (!settings?.lan_enabled) {
      onNotify('请先开启受信设备访问');
      return;
    }
    pairBusy = true;
    try {
      pair = await api.startPair('');
      pairLeft = pair.expires_in;
      if (pairTimer !== null) window.clearInterval(pairTimer);
      pairTimer = window.setInterval(() => {
        pairLeft -= 1;
        if (pairLeft <= 0) stopPair();
      }, 1000);
    } catch (err) {
      onNotify(messageOf(err));
    } finally {
      pairBusy = false;
    }
  }

  function copyPairCode(): void {
    if (!pair) return;
    const done = () => onNotify('配对码已复制 · 2 分钟内有效');
    if (navigator.clipboard?.writeText) {
      navigator.clipboard.writeText(pair.code).then(done).catch(() => onNotify(`配对码：${pair?.code}`));
    } else {
      onNotify(`配对码：${pair?.code}`);
    }
  }

  async function loadDevices(): Promise<void> {
    devicesLoading = true;
    try {
      devices = await api.devices();
    } catch (err) {
      onNotify(`设备列表读取失败：${messageOf(err)}`);
    } finally {
      devicesLoading = false;
    }
  }

  async function revoke(device: DeviceInfo): Promise<void> {
    if (!confirm(`吊销「${device.name}」后，该设备需要重新配对才能访问本机数据。继续吗？`)) return;
    try {
      await api.revokeDevice(device.id);
      onNotify(`已吊销 · ${device.name}`);
      await loadDevices();
    } catch (err) {
      onNotify(`吊销失败：${messageOf(err)}`);
    }
  }

  function stopQr(): void {
    if (qrTimer !== null) {
      window.clearInterval(qrTimer);
      qrTimer = null;
    }
    pollBusy = false;
  }

  function closeLogin(): void {
    stopQr();
    login = null;
    qr = null;
    authUser = '';
    authPass = '';
    formError = '';
    busy = false;
  }

  function finishLogin(label: string): void {
    onNotify(`已登录 · ${label}`);
    closeLogin();
    void onRefresh();
  }

  async function startQr(): Promise<void> {
    const current = login;
    if (!current) return;
    stopQr();
    qrBusy = true;
    formError = '';
    try {
      const result = await api.qrStart(current.provider);
      if (login !== current) return;
      qr = {
        png: result.qr_png ?? '',
        token: result.token ?? '',
        message: result.message || '请使用手机扫码',
        state: 'waiting',
      };
      qrTimer = window.setInterval(() => void pollQr(), 2000);
    } catch (err) {
      if (login === current) qr = { png: '', token: '', message: messageOf(err), state: 'error' };
    } finally {
      qrBusy = false;
    }
  }

  async function pollQr(): Promise<void> {
    const current = login;
    if (!current || !qr || qr.state !== 'waiting' || pollBusy) return;
    pollBusy = true;
    try {
      const result: AuthResult = await api.qrPoll(current.provider, qr.token);
      if (login !== current) return;
      if (result.done) {
        finishLogin(current.label);
        return;
      }
      if (!result.ok) {
        stopQr();
        qr = {
          ...qr,
          state: 'error',
          message: result.message || (result.expired ? '二维码已失效，请重新获取' : '登录已取消'),
        };
        return;
      }
      if (result.message && qr) qr = { ...qr, message: result.message };
    } catch (err) {
      if (login !== current) return;
      stopQr();
      if (qr) qr = { ...qr, state: 'error', message: messageOf(err) };
    } finally {
      pollBusy = false;
    }
  }

  function openQr(provider: ProviderInfo): void {
    closeLogin();
    login = { provider: provider.id, label: provider.label, method: 'qr' };
    void startQr();
  }

  function openPassword(provider: ProviderInfo): void {
    closeLogin();
    login = { provider: provider.id, label: provider.label, method: 'password' };
  }

  async function submitPassword(): Promise<void> {
    const current = login;
    if (!current || busy) return;
    formError = '';
    const user = authUser.trim();
    if (user && !authPass) { formError = '账号和密码必须同时填写'; return; }
    if (!user && authPass) { formError = '账号和密码必须同时填写'; return; }
    if (current.provider === 'chaoxing' && !user) { formError = '请填写账号与密码'; return; }
    busy = true;
    try {
      await api.loginPassword(current.provider, user, authPass);
      finishLogin(current.label);
    } catch (err) {
      formError = messageOf(err);
    } finally {
      busy = false;
    }
  }

  async function refreshLogin(provider: ProviderInfo): Promise<void> {
    if (refreshing) return;
    refreshing = provider.id;
    try {
      const result = await api.refreshLogin(provider.id);
      onNotify(result.message || `登录态已刷新 · ${provider.label}`);
      await onRefresh();
    } catch (err) {
      onNotify(`刷新失败：${messageOf(err)}`);
      if (err instanceof ApiFailure && err.code === 'not_logged_in') await onRefresh();
    } finally {
      refreshing = '';
    }
  }

  async function logout(provider: ProviderInfo): Promise<void> {
    if (!confirm(`退出 ${provider.label} 将清除本机保存的登录凭据，确定吗？`)) return;
    try {
      await api.logout(provider.id);
      onNotify(`已退出 · ${provider.label}`);
      await onRefresh();
    } catch (err) {
      onNotify(`退出失败：${messageOf(err)}`);
    }
  }

  async function checkUpdate(): Promise<void> {
    try {
      health = await api.health();
      onNotify(`当前版本 ${health.version} · 本机服务正常`);
    } catch (err) {
      onNotify(`检查失败：${messageOf(err)}`);
    }
  }

  onMount(() => {
    void loadRemote();
    return () => {
      stopQr();
      if (pairTimer !== null) window.clearInterval(pairTimer);
    };
  });
</script>

<svelte:window on:keydown={(event) => {
  if (event.key !== 'Escape') return;
  if (login) closeLogin();
  else if (accountsOpen) closeAccounts();
}} />

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">本机</p>
      <h1>设置</h1>
      <p class="sub">所有数据保存在这台电脑上，不上传云端{health ? ` · 版本 ${health.version}` : ''}</p>
    </div>
  </div>

  <div class="settings-wrap">
    <section class="card set-card">
      <h2>账号</h2>
      <div class="set-row">
        <div class="label">
          <b>账号与登录</b>
          <span>{accountSummary}</span>
        </div>
        <button class="btn sm" on:click={() => (accountsOpen = true)}>账号设置</button>
      </div>
    </section>

    <section class="card set-card">
      <h2>外观</h2>
      <div class="set-row">
        <div class="label"><b>主题</b><span>跟随系统，或固定为浅色 / 深色</span></div>
        <div class="seg" role="tablist" aria-label="主题">
          <button role="tab" aria-selected={mode === 'system'} on:click={() => onMode('system')}>跟随系统</button>
          <button role="tab" aria-selected={mode === 'light'} on:click={() => onMode('light')}>浅色</button>
          <button role="tab" aria-selected={mode === 'dark'} on:click={() => onMode('dark')}>深色</button>
        </div>
      </div>
      <div class="set-row">
        <div class="label"><b>主题方案</b><span>{THEME_PACKS[pack]?.name ?? '矢车菊'} · {THEME_PACKS[pack]?.desc ?? ''}</span></div>
        <button class="btn sm" on:click={() => (showThemes = !showThemes)}>管理</button>
      </div>
      {#if showThemes}
        <div class="theme-panel">
          <div class="theme-grid">
            {#each Object.values(THEME_PACKS) as item}
              <button class="theme-card" aria-pressed={pack === item.id} on:click={() => onPack(item.id)}>
                <span class="theme-swatches">
                  {#each item.swatches as color}<i style={`background:${color}`}></i>{/each}
                </span>
                <b>{item.name}</b><small>{item.desc}</small>
              </button>
            {/each}
          </div>
          <div class="theme-actions">
            <button class="btn sm" on:click={() => onNotify('已从当前主题创建草稿（编辑器后续开放）')}>从当前主题制作</button>
            <button class="btn sm" on:click={() => onNotify('导入主题文件（后续开放，仅接受颜色令牌）')}>导入主题文件</button>
            <button class="btn sm ghost" on:click={() => onNotify('已导出当前主题令牌（原型未真正写文件）')}>导出当前主题</button>
          </div>
          <p class="theme-note">主题只含颜色令牌，不含脚本、图片或网络请求。导入时会校验对比度；不合法的令牌自动回退到默认值。</p>
        </div>
      {/if}
    </section>

    <section class="card set-card">
      <h2>通知</h2>
      <div class="set-row">
        <div class="label"><b>通知提醒</b><span>新成绩等工具通知的页面内弹窗与桌面通知总开关</span></div>
        <button
          class="switch" role="switch" aria-checked={settings?.notifications ?? true}
          aria-label="通知提醒" disabled={!settings}
          on:click={toggleNotifications}
        ></button>
      </div>
      <div class="set-row">
        <div class="label"><b>通知中心</b><span>右上角铃铛查看最近通知；打开后会标记为已读</span></div>
      </div>
    </section>

    <section class="card set-card">
      <h2>数据刷新</h2>
      <div class="set-row">
        <div class="label"><b>课表</b><span>每 24 小时自动刷新；打开课表页也会刷新</span></div>
        <button class="btn sm" disabled={!!dataBusy} on:click={() => refreshDataset('schedule', '课表')}>
          {dataBusy === 'schedule' ? '刷新中' : '立即刷新'}
        </button>
      </div>
      <div class="set-row">
        <div class="label"><b>课程列表</b><span>每 7 天自动刷新；学期初建议手动刷新一次</span></div>
        <button class="btn sm" disabled={!!dataBusy} on:click={() => refreshDataset('courses', '课程列表')}>
          {dataBusy === 'courses' ? '刷新中' : '立即刷新'}
        </button>
      </div>
      <div class="set-row">
        <div class="label"><b>成绩</b><span>每 24 小时自动刷新；出分后建议手动刷新一次</span></div>
        <button class="btn sm" disabled={!!dataBusy} on:click={() => refreshDataset('grades', '成绩')}>
          {dataBusy === 'grades' ? '刷新中' : '立即刷新'}
        </button>
      </div>
    </section>

    <section class="card set-card">
      <h2>数据与隐私</h2>
      <div class="set-row" style="display:block">
        <div class="level-row"><span class="level-tag l0">L0</span><div class="label"><b>公开数据</b><span>公告、校历 · 允许出站</span></div></div>
        <div class="level-row"><span class="level-tag l1">L1</span><div class="label"><b>个人数据</b><span>课表、待办、消息、成绩 · 仅本机与配对设备</span></div></div>
        <div class="level-row"><span class="level-tag l2">L2</span><div class="label"><b>凭据</b><span>Cookie、token、账密 · 永不进入工具上下文</span></div></div>
      </div>
      <div class="set-row">
        <div class="label"><b>审计日志</b><span>查看每次工具联网与数据读取的元数据</span></div>
        <button class="btn sm" on:click={toggleAudit}>{auditOpen ? '收起' : '查看'}</button>
      </div>
      {#if auditOpen}
        <div class="audit-panel">
          <div class="audit-head">
            <span class="muted" style="font-size:12px">最近 {audit.length} 条 · 只含元数据，不含正文与凭据</span>
            <button class="btn sm ghost" disabled={auditLoading} on:click={loadAudit}>{auditLoading ? '读取中' : '刷新'}</button>
          </div>
          {#if audit.length === 0}
            <p class="theme-note" style="margin:0 18px 14px">暂无审计记录。</p>
          {:else}
            <div class="audit-scroll">
              <table class="audit-table">
                <thead><tr><th>时间</th><th>动作</th><th>目标</th><th>详情</th></tr></thead>
                <tbody>
                  {#each audit as entry (entry.id)}
                    <tr>
                      <td class="nowrap">{auditTime(entry.created_at)}</td>
                      <td>{entry.action}</td>
                      <td>{entry.target ?? entry.tool_id ?? '—'}</td>
                      <td class="audit-detail">{entry.detail ?? ''}</td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          {/if}
        </div>
      {/if}
    </section>

    <section class="card set-card">
      <h2>受信设备</h2>
      <div class="set-row">
        <div class="label"><b>允许受信设备访问</b><span>开启后，同一局域网的配对设备可读取 L0 与 L1 数据</span></div>
        <button
          class="switch" role="switch" aria-checked={settings?.lan_enabled ?? false}
          aria-label="允许受信设备访问" disabled={!settings}
          on:click={toggleLan}
        ></button>
      </div>
      <div class="set-row">
        <div class="label"><b>配对码</b><span>{settings?.lan_enabled ? '6 位数字，2 分钟内有效，仅用于局域网配对' : '开启受信设备访问后才能生成'}</span></div>
        {#if pair}
          <div class="pair-live">
            <div class="pair-code"><span>{pair.code.slice(0, 3)}</span><span>{pair.code.slice(3)}</span></div>
            <span class="countdown">{Math.floor(pairLeft / 60)}:{String(pairLeft % 60).padStart(2, '0')}</span>
            <button class="btn sm ghost" on:click={copyPairCode}>复制</button>
            <button class="btn sm ghost" on:click={stopPair}>取消</button>
          </div>
        {:else}
          <button class="btn sm" disabled={!settings?.lan_enabled || pairBusy} on:click={startPair}>{pairBusy ? '生成中' : '生成配对码'}</button>
        {/if}
      </div>
      <div class="set-row">
        <div class="label"><b>已配对设备</b><span>配对设备只能访问 L0 与 L1，可随时吊销</span></div>
        <button class="btn sm ghost" disabled={devicesLoading} on:click={loadDevices}>{devicesLoading ? '读取中' : '刷新列表'}</button>
      </div>
      {#if devices.length === 0}
        <p class="theme-note" style="margin:0 18px 14px">还没有配对的设备。</p>
      {:else}
        <ul class="device-list">
          {#each devices as device (device.id)}
            <li class="device-row">
              <div>
                <b>{device.name}</b>
                <span>配对于 {formatStamp(device.paired_at)}{device.last_seen ? ` · 最近活跃 ${formatStamp(device.last_seen)}` : ' · 尚未使用'}</span>
              </div>
              <button class="btn sm ghost" on:click={() => revoke(device)}>吊销</button>
            </li>
          {/each}
        </ul>
      {/if}
    </section>

    <section class="card set-card">
      <h2>网络</h2>
      <div class="set-row">
        <div class="label"><b>本机端口</b><span>修改后需重启本机服务才会生效</span></div>
        <div class="port-field">
          <input type="number" min="1" max="65535" bind:value={portValue} disabled={!settings} aria-label="本机端口" />
          <button class="btn sm" disabled={!settings || portSaving} on:click={savePort}>{portSaving ? '保存中' : '保存'}</button>
        </div>
      </div>
    </section>

    <section class="card set-card">
      <h2>关于</h2>
      <div class="set-row">
        <div class="label">
          <b>攀大工具箱</b>
          <span>版本 {health?.version ?? '—'} · 工具 API {status ? 1 : '—'} · 数据库 v{status?.migration.schema_version ?? '—'}</span>
        </div>
        <button class="btn sm ghost" on:click={checkUpdate}>检查服务</button>
      </div>
      {#if status?.migration.legacy_import_at}
        <div class="set-row">
          <div class="label"><b>旧数据迁移</b><span>导入时间 {formatStamp(status.migration.legacy_import_at)}</span></div>
        </div>
      {/if}
    </section>
  </div>

  {#if accountsOpen}
    <div class="modal" role="presentation">
      <div class="modal-scrim" on:click={closeAccounts} role="presentation"></div>
      <div class="modal-card wide" role="dialog" aria-modal="true" aria-label="账号设置">
        <div class="modal-head">
          <h2>账号设置</h2>
          <button class="icon-btn sm" aria-label="关闭" on:click={closeAccounts}><Icon name="x" small /></button>
        </div>
        {#if providers.length === 0}
          <p class="theme-note" style="margin:0">未读取到账号来源，本机服务可能尚未就绪，稍后重试。</p>
        {:else}
          <div class="account-list">
            {#each providers as provider (provider.id)}
              {@const methods = METHODS[provider.id] ?? {}}
              {@const state = stateOf(provider.id)}
              <div class="account-row">
                <div class="label">
                  <b>{provider.label}</b>
                  <span>
                    {state === 'expired'
                      ? '保存的凭据已失效，请重新登录'
                      : `${AUTH_LABELS[provider.auth] ?? provider.auth} · 仅存本机加密目录`}
                  </span>
                </div>
                <span class={`chip ${state === 'logged_in' ? 'brand' : state === 'expired' ? 'red' : ''}`}>{STATE_LABELS[state]}</span>
                <div class="row-actions">
                  {#if methods.qr}
                    <button class={`btn sm ${state === 'expired' ? 'primary' : ''}`} disabled={busy} on:click={() => openQr(provider)}>扫码登录</button>
                  {/if}
                  {#if methods.password}
                    <button class="btn sm" on:click={() => openPassword(provider)}>账密登录</button>
                  {/if}
                  {#if methods.refresh && state === 'logged_in'}
                    <button
                      class="btn sm ghost"
                      title="使用本机保存的凭据免扫码续期"
                      disabled={!!refreshing}
                      on:click={() => refreshLogin(provider)}
                    >{refreshing === provider.id ? '刷新中…' : '刷新登录态'}</button>
                  {/if}
                  {#if state !== 'missing'}
                    <button class="btn sm ghost" on:click={() => logout(provider)}>退出</button>
                  {/if}
                </div>
              </div>
            {/each}
          </div>
        {/if}
        <p class="theme-note">凭据只写入本机加密存储，不进入工具上下文，也不会随请求出站。登录动作由你主动触发。</p>
      </div>
    </div>
  {/if}

  {#if login}
    <div class="modal" role="presentation">
      <div class="modal-scrim" on:click={closeLogin} role="presentation"></div>
      <div class="modal-card" role="dialog" aria-modal="true" aria-label={`${login.label}登录`} tabindex="-1" bind:this={loginCard}>
        <div class="modal-head">
          <h2>{login.method === 'qr' ? '扫码登录' : '账密登录'} · {login.label}</h2>
          <button class="icon-btn sm" aria-label="关闭" on:click={closeLogin}><Icon name="x" small /></button>
        </div>

        {#if login.method === 'qr'}
          <div class="qr-box">
            {#if qrBusy || !qr}
              <p class="qr-state">正在获取二维码…</p>
            {:else if qr.state === 'error' || !qr.png}
              <p class="qr-state error">{qr.message}</p>
            {:else}
              <div class="qr-frame"><img src={qr.png} alt={`${login.label}登录二维码`} /></div>
              <p class="qr-state">{qr.message}</p>
            {/if}
          </div>
          <div class="modal-actions">
            <button class="btn sm ghost" on:click={closeLogin}>关闭</button>
            <button class="btn sm" disabled={qrBusy} on:click={startQr}>{qr?.state === 'error' ? '重新获取' : '刷新二维码'}</button>
          </div>
        {:else}
          <p class="theme-note" style="margin:0 0 12px">
            {login.provider === 'jwci' ? '留空账号密码将使用已保存的教务账密。' : '账号与密码只传给本机账号模块，不会写入日志。'}
          </p>
          <label class="field">
            <span>账号</span>
            <input bind:value={authUser} placeholder="学号 / 手机号" autocomplete="username" />
          </label>
          <label class="field">
            <span>密码</span>
            <input type="password" bind:value={authPass} placeholder="密码" autocomplete="current-password" />
          </label>
          {#if formError}<p class="modal-error">{formError}</p>{/if}
          <div class="modal-actions">
            <button class="btn sm ghost" on:click={closeLogin}>取消</button>
            <button class="btn sm primary" disabled={busy} on:click={submitPassword}>{busy ? '登录中…' : '登录'}</button>
          </div>
        {/if}
      </div>
    </div>
  {/if}
</section>
