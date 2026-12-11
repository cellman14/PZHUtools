<script lang="ts">
  import Icon from './Icon.svelte';
  import type { EmbedEntry } from '../lib/tools';

  export let entry: EmbedEntry;
  export let active = false;
  export let onGo: (hash: string) => void = () => {};
</script>

<button
  class="nav-item"
  aria-current={active ? 'page' : undefined}
  title={entry.toolId}
  on:click={() => onGo(`tool/${entry.toolId}`)}
>
  <Icon name={entry.icon} />{entry.label}
</button>
