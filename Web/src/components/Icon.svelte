<script lang="ts">
  export let name: string;
  export let small = false;
</script>

<svg class="i" class:sm={small} aria-hidden="true"><use href={`#i-${name}`} /></svg>
