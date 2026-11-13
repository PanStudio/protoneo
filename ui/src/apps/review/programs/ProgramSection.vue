<script setup lang="ts">
// One section of a program document: its title and count over a strong rule,
// one sentence on what it decides, then the body. Rows below are ruled.
defineProps<{ id: string; title: string; count?: string | null; lede?: string | null }>()
</script>

<template>
  <section :id="id" class="psec" :aria-labelledby="`${id}-title`">
    <header class="head">
      <div class="line">
        <h2 :id="`${id}-title`">{{ title }}</h2>
        <span v-if="count" class="count">{{ count }}</span>
        <span v-if="$slots.aside" class="aside"><slot name="aside" /></span>
      </div>
      <p v-if="lede || $slots.lede" class="lede"><slot name="lede">{{ lede }}</slot></p>
    </header>
    <div class="body"><slot /></div>
  </section>
</template>

<style scoped>
.psec {
  /* Clears the drive bar, and on a narrow sheet the index strip under it. */
  scroll-margin-top: calc(var(--pn-above, 0px) + var(--pn-space-5));
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  min-width: 0;
}

.head {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  padding-bottom: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border-strong);
}

.line {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px var(--pn-space-3);
}

h2 {
  font-size: var(--pn-text-lg);
}

.count {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
  font-variant-numeric: tabular-nums;
}

.aside {
  margin-left: auto;
  font-size: var(--pn-text-sm);
}

.lede {
  max-width: 72ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.body {
  min-width: 0;
}

@container shell-main (max-width: 900px) {
  .psec {
    scroll-margin-top: calc(var(--pn-above, 0px) + 56px);
  }
}
</style>
