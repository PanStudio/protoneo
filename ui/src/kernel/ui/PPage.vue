<script setup lang="ts">
// Standard page frame (spec 08, section 4): breadcrumb, title and one meta
// line, secondary `actions` then the one ink-filled `primary` action at the top
// right, an optional `route` (PRoute, full width, with whatever rides beside it),
// or a `rail` (PStageRail) and `tabs`, then the body. `flush` removes
// body padding for split layouts. `compact` gives a document surface the
// height: one line of title, no breadcrumb. `sourceTitle` says the title is a
// source's own words, so it is set in the source serif. `lede` is one
// sentence under the title saying what the place is for. The body rises in
// on arrival (09-brand, motion), the head first and the body just after,
// unless the page is a compact workspace. `hold` keeps the body hidden while
// the head waits for what it names (a run's title and facts), so the body is
// not pushed down when they arrive; it rises in once they do.
import { computed } from 'vue'
import PIcon from './PIcon.vue'

const props = withDefaults(defineProps<{ title?: string; crumbs?: { label: string; to?: string }[]; flush?: boolean; wide?: boolean; compact?: boolean; sourceTitle?: boolean; hold?: boolean }>(), {
  title: undefined,
  crumbs: () => [],
})
// A long title (a paper's) steps down a size so it sets in two lines, not four.
const long = computed(() => (props.title?.length ?? 0) > 52)
</script>

<template>
  <div :class="['pn-page', { flush, wide, compact }]">
    <header v-if="title || $slots.title" :class="['head', { 'pn-rise': !compact }]">
      <nav v-if="crumbs.length && !compact" class="crumbs" aria-label="Breadcrumb">
        <template v-for="(c, i) in crumbs" :key="i">
          <RouterLink v-if="c.to" :to="c.to">{{ c.label }}</RouterLink>
          <span v-else>{{ c.label }}</span>
          <span class="sep" aria-hidden="true">/</span>
        </template>
      </nav>
      <div class="row">
        <RouterLink v-if="compact && crumbs[0]?.to" class="back" :to="crumbs[0].to" :aria-label="`Back to ${crumbs[0].label}`" :title="`Back to ${crumbs[0].label}`">
          <PIcon name="left" :size="16" />
        </RouterLink>
        <div class="titles">
          <slot name="title"><h1 :class="['title', { 'pn-source-title': sourceTitle, long }]">{{ title }}</h1></slot>
          <div v-if="$slots.meta" class="meta"><slot name="meta" /></div>
        </div>
        <div v-if="$slots.actions || $slots.primary" class="actions">
          <slot name="actions" />
          <slot name="primary" />
        </div>
      </div>
      <p v-if="$slots.lede && !compact" class="lede"><slot name="lede" /></p>
      <div v-if="$slots.route" class="route"><slot name="route" /></div>
      <div v-if="compact && ($slots.tabs || $slots.rail)" class="strip">
        <div v-if="$slots.tabs" class="tabs"><slot name="tabs" /></div>
        <div v-if="$slots.rail" class="rail"><slot name="rail" /></div>
      </div>
      <template v-else>
        <div v-if="$slots.rail" class="rail"><slot name="rail" /></div>
        <div v-if="$slots.tabs" class="tabs"><slot name="tabs" /></div>
      </template>
    </header>
    <div :class="['body', { 'pn-rise': !compact && !hold, held: hold }]"><slot /></div>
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
  padding: var(--pn-head-top) var(--pn-page-pad) 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.head:not(:has(.tabs, .route)) {
  padding-bottom: var(--pn-head-gap);
}

.route {
  margin-top: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
}

.crumbs {
  display: flex;
  gap: 6px;
  font-size: 13px;
  color: var(--pn-text-faint);
}

.crumbs a {
  color: var(--pn-text-muted);
  text-decoration: none;
}

.crumbs a:hover {
  color: var(--pn-ink);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.crumbs .sep:last-child {
  display: none;
}

.row {
  display: flex;
  align-items: flex-start;
  gap: var(--pn-space-5);
  flex-wrap: wrap;
}

.titles {
  flex: 1;
  min-width: min(100%, 320px);
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

/* A place's name is set like a chapter head: the serif, tight, large. */
.title {
  font-family: var(--pn-font-display);
  font-size: var(--pn-title-size);
  font-weight: 560;
  font-optical-sizing: auto;
  line-height: var(--pn-display-lead);
  letter-spacing: var(--pn-display-track);
  text-wrap: balance;
}

.title.long {
  max-width: 36ch;
  font-size: var(--pn-text-xl);
  line-height: 1.12;
  letter-spacing: -0.016em;
}

.lede {
  max-width: 64ch;
  margin-top: 2px;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
  line-height: 1.5;
}

.meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  column-gap: var(--pn-space-4);
  row-gap: var(--pn-space-1);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.actions {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  flex-wrap: wrap;
}

.rail {
  margin-top: var(--pn-space-3);
}

.tabs {
  margin-top: var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
}

.head:has(.tabs, .route) + .body {
  padding-top: var(--pn-head-gap);
}

.body.held {
  visibility: hidden;
}

.body {
  --pn-rise-from: 70ms;
  flex: 1;
  min-height: 0;
  padding: var(--pn-space-2) var(--pn-page-pad) var(--pn-rhythm);
}

.wide .body,
.wide .head {
  max-width: none;
}

/* A capped page sits in the middle of the sheet, not against its left edge. */
.pn-page:not(.wide) .body,
.pn-page:not(.wide) .head {
  width: 100%;
  max-width: var(--pn-page-max);
  margin-inline: auto;
}

.flush .body {
  padding: 0;
}

.title.pn-source-title {
  font-weight: 500;
  letter-spacing: -0.012em;
}

/* Compact: the bar over a workspace. One line of title with a way back, then
   one strip holding the views on the left and the stage meter on the right. */
.compact .head {
  padding: 10px var(--pn-space-4) 0 var(--pn-space-3);
  gap: 6px;
  background: var(--pn-bg);
}

.compact .route {
  margin: 4px calc(-1 * var(--pn-space-4)) 0 calc(-1 * var(--pn-space-3));
  padding-inline: calc(var(--pn-space-3) + 42px) var(--pn-space-4);
}

.compact .head:not(:has(.strip, .route)) {
  padding-bottom: 10px;
  border-bottom: 1px solid var(--pn-border);
}

.compact .row {
  align-items: center;
  flex-wrap: nowrap;
  gap: var(--pn-space-3);
}

.back {
  flex: none;
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: var(--pn-radius);
  color: var(--pn-text-faint);
  transition:
    background var(--pn-dur-1) var(--pn-ease),
    color var(--pn-dur-1) var(--pn-ease);
}

.back:hover {
  background: var(--pn-surface-muted);
  color: var(--pn-text);
}

.compact .titles {
  min-width: 0;
  gap: 1px;
}

.compact .title {
  overflow: hidden;
  font-size: var(--pn-text-lg);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.compact .title.pn-source-title {
  font-size: calc(var(--pn-text-lg) * 1.06);
  line-height: 1.3;
}

.compact .meta {
  flex-wrap: nowrap;
  overflow: hidden;
  white-space: nowrap;
  font-size: 13px;
  column-gap: var(--pn-space-3);
}

.strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-5);
  margin-inline: calc(-1 * var(--pn-space-3)) calc(-1 * var(--pn-space-4));
  padding-inline: calc(var(--pn-space-3) + 42px) var(--pn-space-4);
  border-bottom: 1px solid var(--pn-border);
}

.strip .tabs {
  flex: none;
  margin-top: 0;
  border-bottom: 0;
}

.strip .rail {
  flex: 0 1 auto;
  min-width: 0;
  margin-top: 0;
}

@media (max-width: 700px) {
  .pn-page {
    --pn-page-pad: var(--pn-space-4);
  }

  .head {
    padding-top: var(--pn-space-5);
  }

  .body {
    padding-bottom: var(--pn-space-6);
  }

  .flush .body {
    padding: 0;
  }

  .compact .head {
    padding-top: var(--pn-space-2);
  }

  .strip,
  .compact .route {
    padding-left: var(--pn-space-3);
  }

  .strip .rail {
    display: none;
  }
}
</style>
