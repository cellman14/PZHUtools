<script lang="ts">
  import Icon from '../components/Icon.svelte';
  import type { Message, News } from '../lib/api';
  import { formatMoment, formatStamp, parseTime, safeUrl } from '../lib/format';

  export let messagesView: Message[] = [];
  export let news: News[] = [];
  export let lastSync: Date | null = null;
  export let onRead: (id: string) => void = () => {};
  export let onReadAll: () => void = () => {};

  const CHANNEL_LABELS: Record<string, string> = {
    board: '公告栏', pdyw: '攀大要闻', tzgg: '通知公告', dorm: '学生社区',
  };
  type CategoryKey = 'study' | 'notice' | 'news' | 'life';
  type FilterKey = 'all' | CategoryKey;
  const CATEGORIES: Array<{ key: FilterKey; label: string }> = [
    { key: 'all', label: '全部' },
    { key: 'study', label: '学习' },
    { key: 'notice', label: '通知公告' },
    { key: 'news', label: '校园新闻' },
    { key: 'life', label: '社区生活' },
  ];
  const CATEGORY_LABELS: Record<CategoryKey, string> = {
    study: '学习', notice: '通知公告', news: '校园新闻', life: '社区生活',
  };
  const CATEGORY_CHIP: Record<CategoryKey, string> = {
    study: 'brand', notice: 'amber', news: 'blue', life: 'violet',
  };
  const CATEGORY_ORDER: Record<CategoryKey, number> = {
    study: 0, notice: 1, news: 2, life: 3,
  };
  const STUDY_WORDS = ['作业', '实验报告', '考试通知'];
  const LIFE_WORDS = [
    '学生社区', '宿舍', '寝室', '公寓', '优寝', '卫生检查', '安全隐患',
    '社区文化', '社区生活', '生活服务', '停水', '停电', '食堂', '维修', '医保', '体检',
  ];
  const NOTICE_WORDS = [
    '通知', '公告', '公示', '方案', '办法', '规定', '细则', '提示', '招聘',
    '报名', '申报', '评审', '选拔', '通报', '简章', '统计表', '审查',
  ];
  const NEWS_WORDS = ['讲座', '报告会', '论坛', '大赛', '竞赛', '活动', '展览', '演出', '读书', '书声', '推荐'];

  let filter: FilterKey = 'all';
  let selected: string | null = null;
  let reading = false;

  type Row = {
    id: string;
    title: string;
    summary: string;
    content: string;
    attachments: Array<{ name: string; url: string; ext: string }>;
    pdfUrl: string;
    time: string | null;
    unread: boolean;
    level: string;
    category: CategoryKey;
    tag: string;
    source: string;
    origin: string;
    url: string | null;
  };

  function contentCategory(title: string, summary: string, sourceKind: string): CategoryKey {
    const text = `${title} ${summary}`;
    if (STUDY_WORDS.some((word) => text.includes(word))) return 'study';
    if (LIFE_WORDS.some((word) => text.includes(word))) return 'life';
    if (title.startsWith('关于') || NOTICE_WORDS.some((word) => title.includes(word))) return 'notice';
    if (NEWS_WORDS.some((word) => title.includes(word))) return 'news';
    if (sourceKind === 'chaoxing') return 'study';
    if (sourceKind === 'dorm') return 'life';
    if (sourceKind === 'board' || sourceKind === 'tzgg') return 'notice';
    return 'news';
  }

  $: rows = ([
    ...messagesView.map((m): Row => {
      const category = contentCategory(m.title, m.summary, 'chaoxing');
      return {
        id: m.id, title: m.title, summary: m.summary, content: m.summary,
        attachments: [], pdfUrl: '', time: m.sent_at, unread: m.unread,
        level: m.level, category, tag: CATEGORY_LABELS[category],
        source: '学习通', origin: m.sender, url: m.url,
      };
    }),
    ...news.map((n): Row => {
      const sourceKind = n.channel in CHANNEL_LABELS
        ? n.channel
        : n.channel.startsWith('dorm-') ? 'dorm' : 'board';
      const category = contentCategory(n.title, n.summary, sourceKind);
      return {
        id: n.id, title: n.title, summary: n.summary,
        content: n.content_text || n.summary,
        attachments: n.attachments ?? [], pdfUrl: n.pdf_url ?? '',
        time: n.published_at, unread: false,
        level: n.level, category, tag: CATEGORY_LABELS[category],
        source: CHANNEL_LABELS[sourceKind], origin: n.department ?? '', url: n.url,
      };
    }),
  ] as Row[])
    .filter((row) => filter === 'all' || row.category === filter)
    .sort((a, b) => {
      const left = parseTime(a.time)?.getTime() ?? 0;
      const right = parseTime(b.time)?.getTime() ?? 0;
      if (right !== left) return right - left;
      return CATEGORY_ORDER[a.category] - CATEGORY_ORDER[b.category];
    });
  $: active = rows.find((row) => row.id === selected) ?? rows[0] ?? null;
  $: activeSource = safeUrl(active?.url);
  $: activePdf = safeUrl(active?.pdfUrl);
  $: activeAttachments = (active?.attachments ?? [])
    .map((item) => ({ ...item, href: safeUrl(item.url) }))
    .filter((item) => item.href);
  $: unread = messagesView.filter((m) => m.unread).length;

  function paragraphs(text: string): string[] {
    return text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  }

  function open(row: Row): void {
    selected = row.id;
    reading = true;
    if (row.unread) onRead(row.id);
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
      <div class="filter-row" role="group" aria-label="按内容筛选">
        {#each CATEGORIES as item}
          <button class="fchip" aria-pressed={filter === item.key} on:click={() => (filter = item.key)}>{item.label}</button>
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
                  <span class={`src src-${row.category}`}>{row.tag}</span>
                  {#if row.origin || row.source}<span>·</span><span>{row.origin || row.source}</span>{/if}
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
            <span class={`chip ${CATEGORY_CHIP[active.category]}`}>{active.tag}</span>
            {#if active.unread}<span class="chip red">未读</span>{/if}
          </div>
          <h2>{active.title}</h2>
          <div class="reader-meta">
            <span>{active.source}</span><span>·</span>
            {#if active.origin}<span>{active.origin}</span><span>·</span>{/if}
            <span>{formatStamp(active.time)}</span><span>·</span><span>数据级别 {active.level}</span><span>·</span><span>只读</span>
          </div>
        </div>
        <div class="reader-body">
          {#if active.content}
            {#each paragraphs(active.content) as paragraph}
              <p>{paragraph}</p>
            {/each}
          {:else if activePdf || activeAttachments.length}
            <p>这条内容只有 PDF 或附件，可在下方直接查看。</p>
          {:else}
            <p>这条内容没有摘要，可在来源页面查看全文。</p>
          {/if}
          {#if activePdf}
            <p><a class="btn ghost" href={activePdf} target="_blank" rel="noopener noreferrer">查看 PDF 原文</a></p>
          {/if}
          {#if activeAttachments.length}
            <div class="reader-attachments">
              <span class="muted">附件</span>
              {#each activeAttachments as attachment}
                <a href={attachment.href} target="_blank" rel="noopener noreferrer">{attachment.name || '附件'}</a>
              {/each}
            </div>
          {/if}
        </div>
        <div class="reader-foot">
          {#if activeSource}
            <a class="btn" href={activeSource} target="_blank" rel="noopener noreferrer" title="在新标签页查看原文"><Icon name="external" />查看原文</a>
          {:else}
            <button class="btn" disabled title={active.url ? '来源链接不是有效的 http(s) 地址' : '上游没有提供链接'}><Icon name="external" />查看原文</button>
          {/if}
          {#if active.unread}<button class="btn ghost" on:click={() => onRead(active.id)}>标为已读</button>{/if}
        </div>
      {:else}
        <div class="reader-body"><p>选择一条消息查看内容。</p></div>
      {/if}
    </article>
  </div>
</section>
