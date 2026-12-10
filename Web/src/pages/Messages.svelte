<script lang="ts">
  import Icon from '../components/Icon.svelte';
  import type { Message, News } from '../lib/api';
  import { formatMoment, formatStamp, parseTime, safeUrl } from '../lib/format';

  export let messagesView: Message[] = [];
  export let news: News[] = [];
  export let lastSync: Date | null = null;
  export let onRead: (id: string) => void = () => {};
  export let onReadAll: () => void = () => {};
  export let onNotify: (text: string) => void = () => {};

  const CHANNEL_LABELS: Record<string, string> = {
    board: '公告栏', pdyw: '攀大要闻', tzgg: '通知公告', dorm: '学生社区',
  };
  const FILTERS = [
    { key: 'all', label: '全部' },
    { key: 'chaoxing', label: '学习通' },
    { key: 'board', label: '公告栏' },
    { key: 'pdyw', label: '攀大要闻' },
    { key: 'tzgg', label: '通知公告' },
    { key: 'dorm', label: '学生社区' },
  ];
  const KIND_ORDER: Record<string, number> = { chaoxing: 0, board: 1, pdyw: 2, tzgg: 3, dorm: 4 };

  let source = 'all';
  let selected: string | null = null;
  let reading = false;

  type Row = {
    id: string;
    title: string;
    summary: string;
    time: string | null;
    unread: boolean;
    level: string;
    kind: string;
    tag: string;
    origin: string;
    url: string | null;
  };

  $: rows = ([
    ...messagesView.map((m): Row => ({
      id: m.id, title: m.title, summary: m.summary, time: m.sent_at, unread: m.unread,
      level: m.level, kind: 'chaoxing', tag: '学习通', origin: m.sender, url: m.url,
    })),
    ...news.map((n): Row => {
      const kind = n.channel in CHANNEL_LABELS
        ? n.channel
        : n.channel.startsWith('dorm-') ? 'dorm' : 'board';
      return {
        id: n.id, title: n.title, summary: n.summary, time: n.published_at, unread: false,
        level: n.level, kind, tag: CHANNEL_LABELS[kind], origin: n.department ?? '', url: n.url,
      };
    }),
  ] as Row[])
    .filter((row) => source === 'all' || row.kind === source)
    .sort((a, b) => {
      const left = parseTime(a.time)?.getTime() ?? 0;
      const right = parseTime(b.time)?.getTime() ?? 0;
      if (right !== left) return right - left;
      return (KIND_ORDER[a.kind] ?? 9) - (KIND_ORDER[b.kind] ?? 9);
    });
  $: active = rows.find((row) => row.id === selected) ?? rows[0] ?? null;
  $: unread = messagesView.filter((m) => m.unread).length;

  function open(row: Row): void {
    selected = row.id;
    reading = true;
    if (row.unread && row.kind === 'chaoxing') onRead(row.id);
  }

  function openSource(row: Row): void {
    if (!row.url) {
      onNotify('这条内容没有可打开的来源链接');
      return;
    }
    const href = safeUrl(row.url);
    if (!href) {
      onNotify('来源链接不是 http(s) 地址，已阻止打开');
      return;
    }
    window.open(href, '_blank', 'noopener');
  }
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">收件箱</p>
      <h1>消息</h1>
      <p class="sub">{unread ? `${unread} 条未读 · ` : '全部已读 · '}{lastSync ? `最近同步 ${formatMoment(lastSync)}` : '本机数据'}</p>
    </div>
    <div class="head-actions"><button class="btn" on:click={onReadAll}><Icon name="check" />全部已读</button></div>
  </div>

  <div class="inbox card" class:reading>
    <div class="inbox-list">
      <div class="filter-row" role="group" aria-label="按来源筛选">
        {#each FILTERS as item}
          <button class="fchip" aria-pressed={source === item.key} on:click={() => (source = item.key)}>{item.label}</button>
        {/each}
      </div>
      <ul>
        {#each rows as row (row.id)}
          <li>
            <button class="inbox-item" data-unread={row.unread} aria-pressed={active?.id === row.id} on:click={() => open(row)}>
              <span class="unread"></span>
              <span>
                <span class="ttl">{row.title}</span>
                <p>
                  <span class={`src src-${row.kind}`}>{row.tag}</span>
                  {#if row.origin}<span>·</span><span>{row.origin}</span>{/if}
                  <span>·</span><span>{formatStamp(row.time)}</span>
                </p>
              </span>
            </button>
          </li>
        {:else}
          <li style="padding:26px;text-align:center;color:var(--ink-3);font-size:12.5px">没有消息。</li>
        {/each}
      </ul>
    </div>

    <article class="reader">
      {#if active}
        <div class="reader-head">
          <div style="display:flex;align-items:center;gap:8px">
            <button class="icon-btn sm reader-back" aria-label="返回列表" on:click={() => (reading = false)}><Icon name="chevron-l" small /></button>
            <span class={`chip ${active.kind === 'chaoxing' ? 'brand' : active.kind === 'tzgg' ? 'amber' : active.kind === 'pdyw' ? 'blue' : 'violet'}`}>{active.tag}</span>
            {#if active.unread}<span class="chip red">未读</span>{/if}
          </div>
          <h2>{active.title}</h2>
          <div class="reader-meta">
            {#if active.origin}<span>{active.origin}</span><span>·</span>{/if}
            <span>{formatStamp(active.time)}</span><span>·</span><span>数据级别 {active.level}</span><span>·</span><span>只读</span>
          </div>
        </div>
        <div class="reader-body"><p>{active.summary || '这条内容没有摘要，可在来源页面查看全文。'}</p></div>
        <div class="reader-foot">
          {#if active.url}
            <button class="btn" on:click={() => openSource(active)}><Icon name="external" />在来源中打开</button>
          {:else}
            <button class="btn" disabled title="上游没有提供链接"><Icon name="external" />在来源中打开</button>
          {/if}
          {#if active.unread}<button class="btn ghost" on:click={() => onRead(active.id)}>标为已读</button>{/if}
        </div>
      {:else}
        <div class="reader-body"><p>选择一条消息查看内容。</p></div>
      {/if}
    </article>
  </div>
</section>
