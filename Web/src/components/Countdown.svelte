<script lang="ts">
  import { onMount } from 'svelte';
  import { parseTime } from '../lib/format';

  export let target = '';
  export let label = '';
  export let onEnd: () => void = () => {};

  let now = Date.now();
  let mounted = false;
  let ended = false;
  let lastDeadline = -1;

  $: deadline = parseTime(target)?.getTime() ?? 0;
  $: left = deadline ? Math.max(0, Math.floor((deadline - now) / 1000)) : 0;
  $: cells = [
    String(Math.floor(left / 86400)),
    String(Math.floor((left % 86400) / 3600)),
    String(Math.floor((left % 3600) / 60)),
    String(left % 60),
  ];
  $: units = ['天', '时', '分', '秒'];

  $: if (deadline !== lastDeadline) {
    lastDeadline = deadline;
    ended = false;
  }
  $: if (mounted && deadline && !ended && now >= deadline) {
    ended = true;
    onEnd();
  }

  onMount(() => {
    mounted = true;
    now = Date.now();
    const timer = window.setInterval(() => { now = Date.now(); }, 1000);
    return () => window.clearInterval(timer);
  });
</script>

{#if deadline}
  <div class="countdown" role="timer" aria-label={label || '倒计时'}>
    {#if label}<p class="cd-label">{label}</p>{/if}
    <div class="cd-row">
      {#each cells as cell, index (index)}
        <div class="cd-cell">
          <b>{cell}</b>
          <span>{units[index]}</span>
        </div>
      {/each}
    </div>
  </div>
{/if}

<style>
  .countdown { display: grid; gap: 8px; container-type: inline-size; }
  .cd-label { margin: 0; color: var(--ink-3); font-size: 11px; }
  .cd-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
  .cd-cell {
    position: relative;
    display: flex; align-items: center; justify-content: center;
    padding: 14px 2px 20px;
    border-radius: 13px;
    background: linear-gradient(180deg, #ffc75e 0%, #f19a1b 100%);
    box-shadow:
      inset 0 0 0 2px rgba(255, 255, 255, 0.55),
      0 7px 16px rgba(241, 154, 27, 0.28);
    color: #fff;
  }
  .cd-cell b {
    font-size: clamp(17px, 9.5cqw, 32px);
    font-weight: 800;
    line-height: 1;
    letter-spacing: -0.5px;
    font-variant-numeric: tabular-nums;
    text-shadow: 0 1px 2px rgba(176, 96, 0, 0.28);
  }
  .cd-cell span {
    position: absolute; right: 7px; bottom: 4px;
    font-size: 10.5px; font-weight: 600; opacity: 0.92;
  }
</style>
