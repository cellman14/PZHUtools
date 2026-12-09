<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import { messageOf, type Todo } from '../lib/api';
  import { dueBucket, formatDue, formatMoment, parseTime, safeUrl } from '../lib/format';

  export let todos: Todo[] = [];
  export let done: Record<string, boolean> = {};
  export let lastSync: Date | null = null;
  export let onToggle: (id: string) => void = () => {};
  export let onNotify: (text: string) => void = () => {};
  export let onRefresh: () => Promise<string> = async () => '';

  let filter: 'all' | 'today' | 'week' = 'all';
  let syncing = false;
  let now = new Date();

  let buckets = new Map<string, Todo[]>();

  $: open = todos.filter((todo) => !done[todo.id]);
  $: {
    buckets = new Map();
    for (const todo of open) {
      const key = dueBucket(todo.deadline, now);
      const list = buckets.get(key) ?? [];
      list.push(todo);
      buckets.set(key, list);
    }
    for (const list of buckets.values()) {
      list.sort((a, b) => {
        const left = parseTime(a.deadline)?.getTime() ?? Number.MAX_SAFE_INTEGER;
        const right = parseTime(b.deadline)?.getTime() ?? Number.MAX_SAFE_INTEGER;
        return left - right;
      });
    }
  }
  $: groups = [
    { key: 'overdue', label: '已逾期', items: buckets.get('overdue') ?? [] },
    { key: 'today', label: '今天', items: buckets.get('today') ?? [] },
    { key: 'week', label: '本周', items: buckets.get('week') ?? [] },
    { key: 'later', label: '之后', items: buckets.get('later') ?? [] },
    { key: 'none', label: '无截止时间', items: buckets.get('none') ?? [] },
  ]
    .filter((group) => {
      if (filter === 'all') return true;
      if (filter === 'today') return group.key === 'overdue' || group.key === 'today';
      return group.key !== 'later' && group.key !== 'none';
    })
    .filter((group) => group.items.length > 0);
  $: overdueCount = (buckets.get('overdue') ?? []).length;

  async function sync(): Promise<void> {
    syncing = true;
    try {
      onNotify(await onRefresh());
    } catch (err) {
      onNotify(`刷新失败：${messageOf(err)}`);
    } finally {
      syncing = false;
    }
  }

  onMount(() => {
    const timer = window.setInterval(() => { now = new Date(); }, 60_000);
    return () => window.clearInterval(timer);
  });
</script>

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">学习通 · 教务</p>
      <h1>待办</h1>
      <p class="sub">
        {open.length} 项未完成{overdueCount ? ` · ${overdueCount} 项已逾期` : ''} · 勾选只保存在本机，不会提交到上游
      </p>
    </div>
    <div class="head-actions"><button class="btn primary" on:click={() => onNotify('新建本地待办后续开放')}><Icon name="plus" />新建待办</button></div>
  </div>

  <div class="filter-bar">
    <div class="seg" role="tablist" aria-label="待办筛选">
      <button role="tab" aria-selected={filter === 'all'} on:click={() => (filter = 'all')}>全部</button>
      <button role="tab" aria-selected={filter === 'today'} on:click={() => (filter = 'today')}>今天</button>
      <button role="tab" aria-selected={filter === 'week'} on:click={() => (filter = 'week')}>本周</button>
    </div>
    <span class="spacer"></span>
    {#if lastSync}<span class="muted" style="font-size:12px">最近同步 {formatMoment(lastSync)}</span>{/if}
    <button class="btn sm" disabled={syncing} on:click={sync}><Icon name="refresh" small />{syncing ? '同步中' : '同步'}</button>
  </div>

  <div class="task-groups">
    {#each groups as group (group.key)}
      <div>
        <p class="group-label">{group.label}<span class="count">{group.items.length}</span><span class="line"></span></p>
        <ul class="card task-card">
          {#each group.items as todo (todo.id)}
            {@const due = formatDue(todo.deadline, now)}
            {@const href = safeUrl(todo.url)}
            <li class="task" data-done={!!done[todo.id]}>
              <button class="check" role="checkbox" aria-checked={!!done[todo.id]} aria-label={`完成 ${todo.title}`} on:click={() => onToggle(todo.id)}><Icon name="check" small /></button>
              <div>
                <p class="task-title">
                  {todo.title}
                  {#if href}<a class="task-open" href={href} target="_blank" rel="noopener" aria-label="在来源中打开" title="在来源中打开"><Icon name="external" small /></a>{/if}
                </p>
                <div class="task-meta">
                  <span class="chip" class:red={due.tone === 'red'} class:amber={due.tone === 'amber'}>{due.text}</span>
                  <span class="dot-sep"></span><span>{todo.course || (todo.kind === 'exam' ? '考试' : '作业')}</span>
                  {#if todo.kind === 'exam'}<span class="chip violet">考试</span>{/if}
                </div>
              </div>
            </li>
          {/each}
        </ul>
      </div>
    {:else}
      <div class="card" style="padding:36px;text-align:center;color:var(--ink-3);font-size:13px">这个筛选下没有待办。</div>
    {/each}
  </div>
</section>
