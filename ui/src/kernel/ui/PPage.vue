<script setup lang="ts">
// Standard page frame: optional breadcrumb, title, meta line and actions,
// then the page body. `flush` removes body padding for split layouts.
withDefaults(defineProps<{ title?: string; crumbs?: { label: string; to?: string }[]; flush?: boolean; wide?: boolean }>(), {
  title: undefined,
  crumbs: () => [],
})
</script>

<template>
  <div :class="['pn-page', { flush, wide }]">
    <header v-if="title || $slots.title" class="head">
      <nav v-if="crumbs.length" class="crumbs" aria-label="Breadcrumb">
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
  padding: 22px 32px 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.head:not(:has(.tabs)) {
  padding-bottom: 18px;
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
  gap: 16px;
  flex-wrap: wrap;
}

.titles {
  flex: 1;
  min-width: min(100%, 320px);
  display: flex;
  flex-direction: column;
  gap: 6px;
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
  column-gap: 14px;
  row-gap: 4px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.tabs {
  margin-top: 6px;
  border-bottom: 1px solid var(--pn-border);
}

.body {
  flex: 1;
  min-height: 0;
  padding: 8px 32px 40px;
}

.wide .body,
.wide .head {
  max-width: none;
}

.pn-page:not(.wide) .body,
.pn-page:not(.wide) .head {
  width: 100%;
  max-width: 1280px;
}

.flush .body {
  padding: 0;
}

@media (max-width: 700px) {
  .head {
    padding: 16px 16px 0;
  }

  .body {
    padding: 8px 16px 32px;
  }

  .flush .body {
    padding: 0;
  }
}
</style>
