<script lang="ts">
  import Icon from './Icon.svelte';
  import Countdown from './Countdown.svelte';
  import Self from './SchemaView.svelte';
  import type { SchemaBlock, SchemaField } from '../lib/api';
  import { safeUrl } from '../lib/format';

  export let blocks: SchemaBlock[] = [];
  export let onAct: (action: string, payload: Record<string, unknown> | null) => void = () => {};
  export let busy = false;
  export let onCountdownEnd: () => void = () => {};

  const SERIES_COLORS = ['var(--brand)', 'var(--blue)', 'var(--violet)', 'var(--amber)'];

  const forms = new WeakMap<SchemaBlock, Record<string, unknown>>();
  let errorBlock: SchemaBlock | null = null;
  let errorText = '';

  function formValues(block: SchemaBlock): Record<string, unknown> {
    let values = forms.get(block);
    if (!values) {
      values = {};
      for (const field of block.fields ?? []) {
        if (field.default !== undefined && field.default !== null) values[field.name] = field.default;
        else if (field.type === 'checkbox') values[field.name] = false;
        else if (field.type === 'select') values[field.name] = field.options?.[0] ?? '';
        else values[field.name] = '';
      }
      forms.set(block, values);
    }
    return values;
  }

  function fieldValue(block: SchemaBlock, field: SchemaField): string {
    const value = formValues(block)[field.name];
    if (value === null || value === undefined) return '';
    return String(value);
  }

  function fieldChecked(block: SchemaBlock, field: SchemaField): boolean {
    return formValues(block)[field.name] === true;
  }

  function inputType(field: SchemaField): string {
    if (field.type === 'password') return 'password';
    if (field.type === 'number') return 'number';
    if (field.type === 'date') return 'date';
    return 'text';
  }

  function setText(block: SchemaBlock, field: SchemaField, event: Event): void {
    formValues(block)[field.name] = (event.currentTarget as HTMLInputElement | HTMLSelectElement).value;
  }

  function setChecked(block: SchemaBlock, field: SchemaField, event: Event): void {
    formValues(block)[field.name] = (event.currentTarget as HTMLInputElement).checked;
  }

  function submit(block: SchemaBlock): void {
    const key = block.action ?? '';
    const values = { ...formValues(block) };
    for (const field of block.fields ?? []) {
      const value = values[field.name];
      const missing = value === '' || value === null || value === undefined || (field.type === 'checkbox' && value !== true);
      if (field.required && missing) {
        errorBlock = block;
        errorText = `请填写「${field.label}」`;
        return;
      }
      if (field.type === 'number' && value !== '' && value !== null && value !== undefined) {
        values[field.name] = Number(value);
      }
    }
    errorBlock = null;
    errorText = '';
    onAct(key, values);
  }

  function chartMax(block: SchemaBlock): number {
    let max = 0;
    for (const series of block.series ?? []) {
      for (const value of series.data) max = Math.max(max, Number(value) || 0);
    }
    return max || 1;
  }

  function barHeight(block: SchemaBlock, value: number): number {
    return Math.round(((Number(value) || 0) / chartMax(block)) * 100);
  }

  function linePoints(block: SchemaBlock, data: number[]): string {
    if (!data.length) return '';
    const max = chartMax(block);
    const step = data.length > 1 ? 100 / (data.length - 1) : 0;
    return data
      .map((raw, index) => {
        const x = data.length > 1 ? index * step : 50;
        const y = 38 - ((Number(raw) || 0) / max) * 34;
        return `${x.toFixed(2)},${y.toFixed(2)}`;
      })
      .join(' ');
  }

  function pieGradient(block: SchemaBlock): string {
    const data = (block.series?.[0]?.data ?? []).map((value) => Math.max(0, Number(value) || 0));
    const total = data.reduce((sum, value) => sum + value, 0);
    if (!total) return 'conic-gradient(var(--surface-3) 0 100%)';
    let acc = 0;
    const parts = data.map((value, index) => {
      const start = (acc / total) * 100;
      acc += value;
      const end = (acc / total) * 100;
      return `${SERIES_COLORS[index % SERIES_COLORS.length]} ${start}% ${end}%`;
    });
    return `conic-gradient(${parts.join(', ')})`;
  }

  type Entry = { kind: 'stats'; stats: SchemaBlock[] } | { kind: 'block'; block: SchemaBlock };

  function groupBlocks(list: SchemaBlock[]): Entry[] {
    const entries: Entry[] = [];
    let stats: SchemaBlock[] = [];
    for (const block of list) {
      if (block.type === 'stat') {
        stats.push(block);
        continue;
      }
      if (stats.length) {
        entries.push({ kind: 'stats', stats });
        stats = [];
      }
      entries.push({ kind: 'block', block });
    }
    if (stats.length) entries.push({ kind: 'stats', stats });
    return entries;
  }

  $: entries = groupBlocks(blocks);
</script>

{#each entries as entry, index (index)}
  {#if entry.kind === 'stats'}
    <div class="sch-stats">
      {#each entry.stats as stat, statIndex (statIndex)}
        <div class="sch-stat"><span>{stat.label}</span><b>{stat.value}</b></div>
      {/each}
    </div>
  {:else}
    {@const block = entry.block}
    {#if block.type === 'heading'}
      <p class={`sch-heading sch-l${block.level ?? 1}`}>{block.text}</p>
    {:else if block.type === 'text'}
      <p class="sch-text">{block.text}</p>
    {:else if block.type === 'countdown'}
      <Countdown target={block.target ?? ''} label={block.label ?? ''} onEnd={onCountdownEnd} />
    {:else if block.type === 'list'}
    <ul class="sch-list">
      {#each block.items ?? [] as item, itemIndex (itemIndex)}
        {@const href = item.url ? safeUrl(item.url) : ''}
        {#if item.action}
          <li class="is-action">
            <button class="sch-li-btn" disabled={busy} on:click={() => onAct(item.action ?? '', null)}>
              <div class="sch-li-head">
                <b>{item.title}</b>
                {#if item.level}<span class="chip">{item.level}</span>{/if}
              </div>
              {#if item.subtitle}<span class="sch-li-sub">{item.subtitle}</span>{/if}
              {#if item.meta}<span class="sch-li-meta">{item.meta}</span>{/if}
            </button>
          </li>
        {:else}
          <li class:is-link={!!href}>
            <div class="sch-li-head">
              {#if href}
                <a class="sch-li-title" {href} target="_blank" rel="noopener">{item.title}<Icon name="external" small /></a>
              {:else}
                <b>{item.title}</b>
              {/if}
              {#if item.level}<span class="chip">{item.level}</span>{/if}
            </div>
            {#if item.subtitle}<span class="sch-li-sub">{item.subtitle}</span>{/if}
            {#if item.meta}<span class="sch-li-meta">{item.meta}</span>{/if}
          </li>
        {/if}
      {/each}
    </ul>
  {:else if block.type === 'table'}
    <div class="sch-table-wrap">
      <table class="sch-table">
        <thead>
          <tr>{#each block.columns ?? [] as column (column.key)}<th>{column.label}</th>{/each}</tr>
        </thead>
        <tbody>
          {#each block.rows ?? [] as row, rowIndex (rowIndex)}
            <tr>{#each row as cell}<td>{cell}</td>{/each}</tr>
          {/each}
        </tbody>
      </table>
    </div>
  {:else if block.type === 'card'}
    <section class="sch-card">
      {#if block.title}<h4>{block.title}</h4>{/if}
      <Self blocks={block.blocks ?? []} {onAct} {busy} {onCountdownEnd} />
    </section>
  {:else if block.type === 'form'}
    <div class="sch-form">
      {#each block.fields ?? [] as field (field.name)}
        <label class="sch-field">
          <span>{field.label}{#if field.required}<i>*</i>{/if}</span>
          {#if field.type === 'select'}
            <select value={fieldValue(block, field)} on:change={(event) => setText(block, field, event)}>
              {#each field.options ?? [] as option}<option>{option}</option>{/each}
            </select>
          {:else if field.type === 'checkbox'}
            <input type="checkbox" checked={fieldChecked(block, field)} on:change={(event) => setChecked(block, field, event)} />
          {:else}
            <input
              type={inputType(field)}
              value={fieldValue(block, field)}
              on:input={(event) => setText(block, field, event)}
            />
          {/if}
        </label>
      {/each}
      <div class="sch-form-foot">
        {#if errorBlock === block}<span class="sch-error">{errorText}</span>{/if}
        <button class="btn sm primary" disabled={busy} on:click={() => submit(block)}>
          {busy ? '提交中…' : block.submit_label}
        </button>
      </div>
    </div>
  {:else if block.type === 'chart'}
    <div class="sch-chart">
      {#if block.chart === 'pie'}
        <div class="sch-pie-row">
          <div class="sch-pie" style={`background:${pieGradient(block)}`}></div>
          <ul class="sch-legend">
            {#each block.labels ?? [] as label, labelIndex (labelIndex)}
              <li><i style={`background:${SERIES_COLORS[labelIndex % SERIES_COLORS.length]}`}></i>{label}<b>{block.series?.[0]?.data[labelIndex] ?? ''}</b></li>
            {/each}
          </ul>
        </div>
      {:else if block.chart === 'line'}
        <svg class="sch-line" viewBox="0 0 100 40" preserveAspectRatio="none">
          {#each block.series ?? [] as series, seriesIndex (seriesIndex)}
            <polyline
              points={linePoints(block, series.data)}
              fill="none"
              stroke={SERIES_COLORS[seriesIndex % SERIES_COLORS.length]}
              stroke-width="1.5"
              vector-effect="non-scaling-stroke"
            />
          {/each}
        </svg>
        <div class="sch-xaxis">
          {#each block.labels ?? [] as label, labelIndex (labelIndex)}<span>{label}</span>{/each}
        </div>
        <ul class="sch-legend">
          {#each block.series ?? [] as series, seriesIndex (seriesIndex)}
            <li><i style={`background:${SERIES_COLORS[seriesIndex % SERIES_COLORS.length]}`}></i>{series.name}</li>
          {/each}
        </ul>
      {:else}
        <div class="sch-bars">
          {#each block.labels ?? [] as label, labelIndex (labelIndex)}
            <div class="sch-bar-group">
              <div class="sch-bar-stack">
                {#each block.series ?? [] as series, seriesIndex (seriesIndex)}
                  <div
                    class="sch-bar"
                    style={`height:${barHeight(block, series.data[labelIndex] ?? 0)}%;background:${SERIES_COLORS[seriesIndex % SERIES_COLORS.length]}`}
                    title={`${series.name}: ${series.data[labelIndex] ?? 0}`}
                  ></div>
                {/each}
              </div>
              <span>{label}</span>
            </div>
          {/each}
        </div>
        <ul class="sch-legend">
          {#each block.series ?? [] as series, seriesIndex (seriesIndex)}
            <li><i style={`background:${SERIES_COLORS[seriesIndex % SERIES_COLORS.length]}`}></i>{series.name}</li>
          {/each}
        </ul>
      {/if}
    </div>
  {:else if block.type === 'button'}
    <div class="sch-actions">
      <button class="btn sm" disabled={busy} on:click={() => onAct(block.action ?? '', null)}>{block.label}</button>
    </div>
  {:else if block.type === 'divider'}
      <hr class="sch-divider" />
    {/if}
  {/if}
{/each}
