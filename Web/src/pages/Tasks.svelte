<script lang="ts">
  import { onMount } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import { messageOf, type Todo } from '../lib/api';
  import { dueBucket, formatDue, formatMoment, parseTime, safeUrl } from '../lib/format';

  export let todos: Todo[] = [];
  export let hiddenTodos: Todo[] = [];
  export let lastSync: Date | null = null;
  export let onNotify: (text: string) => void = () => {};
  export let onRefresh: () => Promise<string> = async () => '';
  export let onHideTodo: (id: string) => void = () => {};
  export let onRestoreTodo: (id: string) => void = () => {};

  let filter: 'all' | 'today' | 'week' | 'hidden' = 'all';
  let syncing = false;
  let now = new Date();
  let pendingHide: Todo | null = null;
  let hideDialog: HTMLDivElement | null = null;

  let buckets = new Map<string, Todo[]>();

  $: open = todos;
  $: if (filter === 'hidden' && hiddenTodos.length === 0) filter = 'all';
  $: if (pendingHide && hideDialog) hideDialog.focus();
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

  function confirmHide(): void {
    if (!pendingHide) return;
    const id = pendingHide.id;
    pendingHide = null;
    onHideTodo(id);
  }

  function onWindowKeydown(event: KeyboardEvent): void {
    if (event.key === 'Escape' && pendingHide) pendingHide = null;
  }

  onMount(() => {
    const timer = window.setInterval(() => { now = new Date(); }, 60_000);
    return () => window.clearInterval(timer);
  });
</script>

<svelte:window on:keydown={onWindowKeydown} />

<section class="page is-active">
  <div class="page-head">
    <div>
      <p class="eyebrow">学习通 · 教务</p>
      <h1>待办</h1>
      <p class="sub">
        {open.length} 项未完成{overdueCount ? ` · ${overdueCount} 项已逾期` : ''} · 完成状态与学习通同步
      </p>
    </div>
    <div class="head-actions"><button class="btn primary" on:click={() => onNotify('新建本地待办后续开放')}><Icon name="plus" />新建待办</button></div>
  </div>

  <div class="filter-bar">
    <div class="seg" role="tablist" aria-label="待办筛选">
      <button role="tab" aria-selected={filter === 'all'} on:click={() => (filter = 'all')}>全部</button>
      <button role="tab" aria-selected={filter === 'today'} on:click={() => (filter = 'today')}>今天</button>
      <button role="tab" aria-selected={filter === 'week'} on:click={() => (filter = 'week')}>本周</button>
      {#if hiddenTodos.length > 0}
        <button role="tab" aria-selected={filter === 'hidden'} on:click={() => (filter = 'hidden')}>已屏蔽 {hiddenTodos.length}</button>
      {/if}
    </div>
    <span class="spacer"></span>
    {#if lastSync}<span class="muted" style="font-size:12px">最近同步 {formatMoment(lastSync)}</span>{/if}
    <button class="btn sm" disabled={syncing} on:click={sync}><Icon name="refresh" small />{syncing ? '同步中' : '同步'}</button>
  </div>

  <div class="task-groups">
    {#if filter === 'hidden'}
      <div>
        <p class="group-label">已屏蔽<span class="count">{hiddenTodos.length}</span><span class="line"></span></p>
        <ul class="card task-card">
          {#each hiddenTodos as todo (todo.id)}
            <li class="task">
              <div>
                <p class="task-title">{todo.title}</p>
                <div class="task-meta">
                  <span>{todo.course || (todo.kind === 'exam' ? '考试' : '作业')}</span>
                  {#if todo.deadline}<span class="dot-sep"></span><span>{formatDue(todo.deadline, now).text}</span>{/if}
                </div>
              </div>
              <button class="btn sm ghost" on:click={() => onRestoreTodo(todo.id)}>恢复显示</button>
            </li>
          {/each}
        </ul>
      </div>
    {:else}
      {#each groups as group (group.key)}
        <div>
          <p class="group-label">{group.label}<span class="count">{group.items.length}</span><span class="line"></span></p>
          <ul class="card task-card">
            {#each group.items as todo (todo.id)}
              {@const due = formatDue(todo.deadline, now)}
              {@const href = safeUrl(todo.url)}
              <li class="task">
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
                <button
                  class="task-hide" title="屏蔽这项作业" aria-label={`屏蔽待办：${todo.title}`}
                  on:click={() => (pendingHide = todo)}
                >屏蔽</button>
              </li>
            {/each}
          </ul>
        </div>
      {:else}
        <div class="card" style="padding:36px;text-align:center;color:var(--ink-3);font-size:13px">这个筛选下没有待办。</div>
      {/each}
    {/if}
  </div>

  {#if pendingHide}
    <div class="modal" role="presentation">
      <div class="modal-scrim" on:click={() => (pendingHide = null)} role="presentation"></div>
      <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="hide-todo-heading" tabindex="-1" bind:this={hideDialog}>
        <div class="modal-head">
          <h2 id="hide-todo-heading">屏蔽这项作业？</h2>
          <button class="icon-btn sm" aria-label="关闭" on:click={() => (pendingHide = null)}><Icon name="x" small /></button>
        </div>
        <p class="theme-note" style="margin:0 0 12px">屏蔽后会从待办列表、首页今日待办和数量统计中隐藏，不会删除或修改学习通上的原始作业。</p>
        <div class="hide-preview">
          <b>{pendingHide.title}</b>
          <span>{pendingHide.course || (pendingHide.kind === 'exam' ? '考试' : '作业')}{pendingHide.deadline ? ` · ${formatDue(pendingHide.deadline, now).text}` : ''}</span>
        </div>
        <p class="theme-note">之后可在待办页的「已屏蔽」中随时恢复显示。</p>
        <div class="modal-actions">
          <button class="btn sm ghost" on:click={() => (pendingHide = null)}>取消</button>
          <button class="btn sm danger" on:click={confirmHide}>确认屏蔽</button>
        </div>
      </div>
    </div>
  {/if}
</section>
