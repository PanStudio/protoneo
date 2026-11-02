<script setup lang="ts">
// Standard page frame: optional breadcrumb, title, meta line and actions,
// then the page body. `flush` removes body padding for split layouts. `compact`
// gives a document surface the height: one line of title, no breadcrumb.
withDefaults(defineProps<{ title?: string; crumbs?: { label: string; to?: string }[]; flush?: boolean; wide?: boolean; compact?: boolean }>(), {
  title: undefined,
  crumbs: () => [],
})
</script>

<template>
  <div :class="['pn-page', { flush, wide, compact }]">
    <header v-if="title || $slots.title" class="head">
      <nav v-if="crumbs.length && !compact" class="crumbs" aria-label="Breadcrumb">
        <template v-for="(c, i) in crumbs" :key="i">
          <RouterLink v-if="c.to" :to="c.to">{{ c.label }}</RouterLink>
          <span v-else>{{ c.label }}</span>
          <span class="sep" aria-hidden="true">/</span>
        </template>
      </nav>
      <div class="row">
        <div class="titles">
          <slot name="title"><h1 class="title">{{ title }}</h1></slot>
          <div v-if="$slots.meta" class="meta"><slot name="meta" /></div>
        </div>
        <div v-if="$slots.actions" class="actions"><slot name="actions" /></div>
      </div>
      <div v-if="$slots.tabs" class="tabs"><slot name="tabs" /></div>
    </header>
    <div class="body"><slot /></div>
  </div>
</template>

<style scoped>
.pn-page {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}

.head {
  padding: 32px var(--pn-space-6) 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.head:not(:has(.tabs)) {
  padding-bottom: 28px;
}

.crumbs {
  display: flex;
  gap: 6px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.crumbs a {
  color: var(--pn-text-faint);
}

.crumbs .sep:last-child {
  display: none;
}

.row {
  display: flex;
  align-items: flex-start;
  gap: 24px;
  flex-wrap: wrap;
}

.titles {
  flex: 1;
  min-width: min(100%, 320px);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.title {
  font-size: var(--pn-text-xl);
  letter-spacing: -0.02em;
  text-wrap: balance;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  column-gap: 18px;
  row-gap: 8px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.tabs {
  margin-top: 14px;
  border-bottom: 1px solid var(--pn-border);
}

.body {
  flex: 1;
  min-height: 0;
  padding: 16px var(--pn-space-6) 56px;
}

.wide .body,
.wide .head {
  max-width: none;
}

.pn-page:not(.wide) .body,
.pn-page:not(.wide) .head {
  width: 100%;
  max-width: var(--pn-page-max);
}

.flush .body {
  padding: 0;
}

.compact .head {
  padding-top: var(--pn-space-3);
  gap: 0;
}

.compact .row {
  align-items: center;
  flex-wrap: nowrap;
}

.compact .titles {
  min-width: 0;
  gap: 2px;
}

.compact .title {
  overflow: hidden;
  font-size: var(--pn-text-lg);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.compact .tabs {
  margin-top: var(--pn-space-1);
}

@media (max-width: 700px) {
  .head {
    padding: 20px 20px 0;
  }

  .body {
    padding: 12px 20px 36px;
  }

  .flush .body {
    padding: 0;
  }

  .compact .head {
    padding-top: var(--pn-space-2);
  }
}
</style>
